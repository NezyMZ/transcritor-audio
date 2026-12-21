# -*- coding: utf-8 -*-
"""
Transcritor de Janela (Windows e Mac)
--------------------------------
- Escuta o áudio que sai do computador (Windows: WASAPI loopback; Mac: BlackHole),
  ou seja, o som da janela da escola.
- Detecta automaticamente quando alguém fala (ignora silêncio e chiado).
- Reduz o chiado e transcreve com Whisper (offline, faster-whisper).
- Guarda tudo em transcricoes.txt e numa lista na tela.
- Ao apertar a tecla de atalho, digita o texto onde o cursor estiver.

Atalhos padrão:
  F8 -> digita o item selecionado na lista (por padrão, o último ouvido)
  F9 -> digita o próximo item da fila (em ordem, um por vez)
"""
import os
import sys
import subprocess

# app sem console (.exe/.app): stdout/stderr são None e quebram o download do modelo
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

# download do modelo de voz: esconde o aviso (inofensivo) de HF_TOKEN
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
import json
import time
import queue
import string
import threading
import datetime
from collections import deque
from math import gcd

import numpy as np
import tkinter as tk
from tkinter import ttk, messagebox

from scipy.signal import resample_poly, butter, sosfilt, sosfilt_zi

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

pyaudio = sd = None
if IS_WIN:
    import pyaudiowpatch as pyaudio
    import keyboard as kbwin
else:
    import sounddevice as sd
    from pynput import keyboard as pk

try:
    import noisereduce as nr
except ImportError:
    nr = None

try:
    import webrtcvad
except Exception:
    webrtcvad = None

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
FROZEN = getattr(sys, "frozen", False)   # rodando como .exe / .app (PyInstaller)


def _pasta_dados():
    """Onde ficam config.json e transcricoes.txt."""
    if FROZEN and sys.platform == "darwin":
        # dentro do .app não se deve gravar: usa ~/Library/Application Support
        p = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Transcritor")
        os.makedirs(p, exist_ok=True)
        return p
    if FROZEN:
        return os.path.dirname(sys.executable)   # Windows: ao lado do .exe
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = _pasta_dados()
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
HIST_PATH = os.path.join(APP_DIR, "transcricoes.txt")

DEFAULT_CFG = {
    "modelo": "small.en",       # *.en = só inglês (mais preciso); ou tiny, base, small, medium, large-v3
    "dispositivo": "cpu",       # cpu ou cuda (placa NVIDIA)
    "idioma": "en",             # en, pt, es ... ou "auto"
    "tecla_digitar": "f8",
    "tecla_fila": "f9",
    "sensibilidade": 3.0,       # fala precisa ser X vezes mais alta que o chiado
    "silencio_ms": 700,         # silêncio que encerra uma frase
    "min_fala_ms": 200,
    "max_fala_s": 30,
    "reduzir_ruido": True,
    "remover_pontuacao": True,
    "minusculas": False,
    "enter_apos": False,
    "dica": "",                 # palavras/contexto que ajudam o Whisper
}

FONTE = "Helvetica" if IS_MAC else "Segoe UI"
FRAME_MS = 30
ABS_MIN_RMS = 0.002            # abaixo disso é silêncio, sempre
START_FRAMES = 3              # quadros seguidos com voz para iniciar (~90 ms)
PREROLL_FRAMES = 10           # 300 ms guardados antes do início da fala
NOISE_WIN_FRAMES = 66         # ~2 s para estimar o nível do chiado (mínimo)

ALUCINACOES = (
    "legendas pela comunidade", "amara.org", "obrigado por assistir",
    "inscreva-se", "legendado por", "subtitles by", "thanks for watching",
    "thank you for watching", "please subscribe", "like and subscribe",
    "transcrição e legendas", "legenda adriana",
)


def carregar_cfg():
    cfg = dict(DEFAULT_CFG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def salvar_cfg(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Teclado: atalhos globais + digitação (Windows: keyboard / Mac: pynput)
# ---------------------------------------------------------------------------
class TecladoWin:
    def __init__(self):
        self.handles = []

    def registrar(self, mapa):
        for h in self.handles:
            try:
                kbwin.remove_hotkey(h)
            except Exception:
                pass
        self.handles = [kbwin.add_hotkey(hk, cb, suppress=True) for hk, cb in mapa.items()]

    def capturar(self, cb):
        self.registrar({})
        threading.Thread(target=lambda: cb(kbwin.read_hotkey(suppress=False)), daemon=True).start()

    def digitar(self, texto, enter=False):
        kbwin.write(texto, delay=0.005)
        if enter:
            kbwin.send("enter")

    def nome(self, hk):
        return hk.upper()

    def aviso(self):
        return None

    def parar(self):
        try:
            kbwin.unhook_all()
        except Exception:
            pass


# códigos de tecla do Mac (teclado ANSI) -> caractere, só para exibir o nome
_VK_MAC = {0: "A", 1: "S", 2: "D", 3: "F", 4: "H", 5: "G", 6: "Z", 7: "X", 8: "C", 9: "V",
           11: "B", 12: "Q", 13: "W", 14: "E", 15: "R", 16: "Y", 17: "T", 18: "1", 19: "2",
           20: "3", 21: "4", 22: "6", 23: "5", 24: "=", 25: "9", 26: "7", 27: "-", 28: "8",
           29: "0", 30: "]", 31: "O", 32: "U", 33: "[", 34: "I", 35: "P", 37: "L", 38: "J",
           39: "'", 40: "K", 41: ";", 42: "\\", 43: ",", 44: "/", 45: "N", 46: "M", 47: ".",
           50: "`"}
_SIMB_MAC = {"ctrl": "⌃", "alt": "⌥", "shift": "⇧", "cmd": "⌘"}


class TecladoMac:
    def __init__(self):
        K = pk.Key
        self.MODS = {K.cmd: "cmd", K.cmd_r: "cmd", K.alt: "alt", K.alt_r: "alt",
                     K.ctrl: "ctrl", K.ctrl_r: "ctrl", K.shift: "shift", K.shift_r: "shift"}
        self.ctl = pk.Controller()
        self.mods = set()
        self.mapa = {}
        self.captura = None
        self.ocupado = False
        self.listener = pk.Listener(on_press=self._press, on_release=self._release)
        self.listener.start()

    def _id(self, key):
        if isinstance(key, pk.Key):
            return key.name
        vk = getattr(key, "vk", None)
        return f"k{vk}" if vk is not None else (key.char or "?").lower()

    def _press(self, key):
        m = self.MODS.get(key)
        if m:
            self.mods.add(m)
            return
        if self.ocupado:          # ignora o que nós mesmos estamos digitando
            return
        combo = "+".join(sorted(self.mods) + [self._id(key)])
        if self.captura:
            cb, self.captura = self.captura, None
            cb(combo)
            return
        f = self.mapa.get(combo)
        if f:
            f()

    def _release(self, key):
        m = self.MODS.get(key)
        if m:
            self.mods.discard(m)

    def registrar(self, mapa):
        self.mapa = dict(mapa)

    def capturar(self, cb):
        self.captura = cb

    def digitar(self, texto, enter=False):
        self.ocupado = True
        try:
            self.ctl.type(texto)
            if enter:
                self.ctl.tap(pk.Key.enter)
        finally:
            time.sleep(0.05)
            self.ocupado = False

    def nome(self, hk):
        partes = hk.split("+")
        tecla = partes[-1]
        if tecla.startswith("k") and tecla[1:].isdigit():
            tecla = _VK_MAC.get(int(tecla[1:]), tecla)
        return "".join(_SIMB_MAC.get(p, p) for p in partes[:-1]) + tecla.upper()

    def aviso(self):
        if getattr(self.listener, "IS_TRUSTED", True) is False:
            return ("Sem permissão de teclado. Vá em Ajustes do Sistema > Privacidade e Segurança "
                    "> Acessibilidade e Monitoramento de Entrada, ative o "
                    + ("Transcritor" if FROZEN else "Terminal") + " e reabra o app.")
        return None

    def parar(self):
        try:
            self.listener.stop()
        except Exception:
            pass


def _ajustar(x, n):
    if len(x) >= n:
        return x[:n]
    return np.pad(x, (0, n - len(x)))


# ---------------------------------------------------------------------------
# Escuta do áudio do sistema + detecção de fala
# ---------------------------------------------------------------------------
class Escuta(threading.Thread):
    def __init__(self, app):
        super().__init__(daemon=True)
        self.app = app
        self.parar = threading.Event()
        self.q = queue.Queue()
        self.pa = None
        self.stream = None

    def _config_taxa(self, rate, ch):
        self.rate = int(rate)
        self.ch = max(1, int(ch))
        self.frame = int(self.rate * FRAME_MS / 1000)
        g = gcd(16000, self.rate)
        self.up, self.down = 16000 // g, self.rate // g

    def _abrir_mac(self):
        dev = None
        for i, d in enumerate(sd.query_devices()):
            if "blackhole" in d["name"].lower() and d["max_input_channels"] > 0:
                dev = (i, d)
                break
        if dev is None:
            raise RuntimeError("BlackHole não encontrado. Instale o BlackHole 2ch e reinicie o app.")
        i, d = dev
        self._config_taxa(d["default_samplerate"], min(2, d["max_input_channels"]))

        def cb(indata, frames, t, status):
            self.q.put(indata.copy())

        self.stream = sd.InputStream(device=i, channels=self.ch, samplerate=self.rate,
                                     dtype="float32", blocksize=self.frame, callback=cb)
        self.stream.start()
        return d["name"]

    def _fechar(self):
        try:
            if IS_MAC:
                self.stream.stop()
                self.stream.close()
            else:
                self.stream.stop_stream()
                self.stream.close()
                self.pa.terminate()
        except Exception:
            pass

    def _abrir(self):
        if IS_MAC:
            return self._abrir_mac()
        self.pa = pyaudio.PyAudio()
        try:
            wasapi = self.pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        except OSError:
            raise RuntimeError("WASAPI não disponível neste Windows.")
        saida = self.pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
        if not saida.get("isLoopbackDevice"):
            achou = None
            for lb in self.pa.get_loopback_device_info_generator():
                if saida["name"] in lb["name"]:
                    achou = lb
                    break
            if achou is None:
                raise RuntimeError("Não achei o loopback da saída de som padrão.")
            saida = achou

        self._config_taxa(saida["defaultSampleRate"], saida["maxInputChannels"])

        def cb(in_data, frame_count, time_info, status):
            self.q.put(in_data)
            return (None, pyaudio.paContinue)

        self.stream = self.pa.open(
            format=pyaudio.paFloat32, channels=self.ch, rate=self.rate,
            input=True, input_device_index=saida["index"],
            frames_per_buffer=self.frame, stream_callback=cb,
        )
        self.stream.start_stream()
        return saida["name"]

    def run(self):
        try:
            nome = self._abrir()
        except Exception as e:
            self.app.ui(("erro", f"Falha ao abrir o áudio: {e}"))
            self.app.ui(("escuta_parou",))
            return

        self.app.ui(("status", f"Ouvindo: {nome}"))

        # filtro de banda de voz, só para medir energia (não altera o áudio gravado)
        self.sos = butter(4, [150, 3800], btype="bandpass", fs=self.rate, output="sos")
        self.zi = sosfilt_zi(self.sos) * 0.0
        self.vad = webrtcvad.Vad(3) if webrtcvad else None

        self.hist_rms = deque(maxlen=NOISE_WIN_FRAMES)
        self.preroll = deque(maxlen=PREROLL_FRAMES)
        self.noise_buf = deque(maxlen=50)
        self.falando = False
        self.seg = []
        self.seguidos = 0
        self.silencio = 0
        self.ult_nivel = 0.0

        buf = np.zeros(0, np.float32)
        espera = 0.1
        while not self.parar.is_set():
            try:
                data = self.q.get(timeout=espera)
                if isinstance(data, (bytes, bytearray)):
                    data = np.frombuffer(data, np.float32).reshape(-1, self.ch)
                x = data.mean(axis=1)
            except queue.Empty:
                # loopback não envia nada quando nada está tocando -> é silêncio
                x = np.zeros(int(self.rate * espera), np.float32)
            buf = np.concatenate([buf, x])
            while len(buf) >= self.frame:
                f, buf = buf[: self.frame], buf[self.frame:]
                self._processar(f.astype(np.float32))

        self._fechar()

    def _processar(self, f):
        cfg = self.app.cfg
        y, self.zi = sosfilt(self.sos, f, zi=self.zi)
        rms = float(np.sqrt(np.mean(y * y)))

        # nível do chiado = mínimo da energia nos últimos ~2 s
        if rms > 1e-6:
            self.hist_rms.append(rms)
        ruido = min(self.hist_rms) if self.hist_rms else 0.0
        limiar = max(ABS_MIN_RMS, ruido * float(cfg["sensibilidade"]))

        voz = rms > limiar
        if voz and self.vad is not None:
            f16 = _ajustar(resample_poly(f, self.up, self.down), 480)
            pcm = (np.clip(f16, -1, 1) * 32767).astype(np.int16).tobytes()
            try:
                voz = self.vad.is_speech(pcm, 16000)
            except Exception:
                pass

        agora = time.time()
        if agora - self.ult_nivel > 0.1:
            self.ult_nivel = agora
            self.app.ui(("nivel", rms, limiar))

        if not self.falando:
            self.preroll.append(f)
            if not voz and rms > 1e-5:
                self.noise_buf.append(f)
            self.seguidos = self.seguidos + 1 if voz else 0
            if self.seguidos >= START_FRAMES:
                self.falando = True
                self.seg = list(self.preroll)
                self.silencio = 0
                self.app.ui(("status", "🎙️ Fala detectada..."))
            return

        self.seg.append(f)
        self.silencio = 0 if voz else self.silencio + 1
        dur_ms = len(self.seg) * FRAME_MS
        fim = self.silencio * FRAME_MS >= int(cfg["silencio_ms"])
        if fim or dur_ms >= float(cfg["max_fala_s"]) * 1000:
            # mantém só ~200 ms do silêncio final
            corte = max(0, self.silencio - int(200 / FRAME_MS))
            frames = self.seg[: len(self.seg) - corte] if corte else self.seg
            fala_ms = (len(frames) - PREROLL_FRAMES) * FRAME_MS
            self.falando = False
            self.seguidos = 0
            self.seg = []
            self.preroll.clear()
            if fala_ms >= int(cfg["min_fala_ms"]):
                audio = np.concatenate(frames)
                ruido = np.concatenate(list(self.noise_buf)) if len(self.noise_buf) >= 15 else None
                self.app.transcritor.enfileirar(audio, self.rate, ruido)
                self.app.ui(("status", "⏳ Transcrevendo..."))
            else:
                self.app.ui(("status", "Ouvindo..."))


# ---------------------------------------------------------------------------
# Transcrição (Whisper)
# ---------------------------------------------------------------------------
class Transcritor(threading.Thread):
    def __init__(self, app):
        super().__init__(daemon=True)
        self.app = app
        self.q = queue.Queue()
        self.model = None
        self.recarregar = threading.Event()
        self.recarregar.set()

    def enfileirar(self, audio, sr, ruido):
        self.q.put((audio, sr, ruido))

    def _carregar(self):
        from faster_whisper import WhisperModel
        cfg = self.app.cfg
        dev = cfg["dispositivo"]
        tipo = "float16" if dev == "cuda" else "int8"
        self.app.ui(("status", f"Carregando modelo '{cfg['modelo']}' ({dev})... "
                               "na 1ª vez ele é baixado, aguarde."))
        try:
            self.model = WhisperModel(cfg["modelo"], device=dev, compute_type=tipo)
        except Exception as e:
            if dev != "cpu":
                self.app.ui(("erro", f"Falha com {dev} ({e}). Usando CPU."))
                self.model = WhisperModel(cfg["modelo"], device="cpu", compute_type="int8")
            else:
                raise
        self.app.ui(("status", "Modelo pronto. Ouvindo..."))

    def _preparar(self, audio, sr, ruido):
        cfg = self.app.cfg
        g = gcd(16000, sr)
        up, down = 16000 // g, sr // g
        a = resample_poly(audio, up, down).astype(np.float32)
        if cfg["reduzir_ruido"] and nr is not None and ruido is not None:
            r = resample_poly(ruido, up, down).astype(np.float32)
            if np.sqrt(np.mean(r * r)) > 1e-4:   # só se houver chiado de verdade
                try:
                    a = nr.reduce_noise(y=a, sr=16000, y_noise=r, stationary=True,
                                        prop_decrease=0.85).astype(np.float32)
                except Exception:
                    pass
        pico = float(np.max(np.abs(a))) if len(a) else 0.0
        if pico > 1e-4:
            a = a / pico * 0.9
        pad = np.zeros(int(16000 * 0.3), np.float32)
        return np.concatenate([pad, a, pad])

    def _limpar_texto(self, texto):
        cfg = self.app.cfg
        t = " ".join(texto.split())
        baixo = t.lower()
        if any(h in baixo for h in ALUCINACOES):
            return ""
        if cfg["remover_pontuacao"]:
            t = t.strip(string.punctuation + "…¡¿«»“”‘’ ")
        if cfg["minusculas"]:
            t = t.lower()
        return t

    def run(self):
        while True:
            if self.recarregar.is_set():
                self.recarregar.clear()
                try:
                    self._carregar()
                except Exception as e:
                    self.app.ui(("erro", f"Não foi possível carregar o modelo: {e}"))
                    return
            try:
                item = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            if item is None:
                return
            audio, sr, ruido = item
            try:
                a = self._preparar(audio, sr, ruido)
                cfg = self.app.cfg
                idioma = None if cfg["idioma"] == "auto" else cfg["idioma"]
                segs, _ = self.model.transcribe(
                    a, language=idioma, beam_size=5, best_of=5,
                    temperature=[0.0, 0.2, 0.4],
                    vad_filter=True,
                    vad_parameters={"min_silence_duration_ms": 400},
                    condition_on_previous_text=False,
                    no_speech_threshold=0.6,
                    initial_prompt=cfg["dica"] or None,
                    without_timestamps=True,
                )
                partes = [s.text.strip() for s in segs
                          if s.no_speech_prob < 0.6 and s.avg_logprob > -1.2]
                texto = self._limpar_texto(" ".join(partes))
            except Exception as e:
                self.app.ui(("erro", f"Erro na transcrição: {e}"))
                continue
            if texto:
                self.app.adicionar(texto)
            else:
                self.app.ui(("status", "Ouvindo... (som ignorado: não era fala)"))


# ---------------------------------------------------------------------------
# Interface
# ---------------------------------------------------------------------------
class App:
    def __init__(self):
        self.cfg = carregar_cfg()
        self.uiq = queue.Queue()
        self.lock = threading.Lock()
        self.itens = []          # [{"texto", "hora", "digitado"}]
        self.sel_idx = None      # item digitado pela tecla F8
        self.fila_idx = 0        # próximo item da tecla F9
        self.escuta = None

        self.root = tk.Tk()
        # o teclado (pynput) só depois da janela existir, para não disputar o AppKit
        self.teclado = TecladoMac() if IS_MAC else TecladoWin()
        self.root.title("Transcritor de Janela")
        self.root.geometry("640x620")
        self.root.attributes("-topmost", False)
        self._montar()

        self.transcritor = Transcritor(self)
        self.transcritor.start()
        self.registrar_teclas()
        self.iniciar_escuta()
        aviso = self.teclado.aviso()
        if aviso:
            self.root.after(3000, lambda: messagebox.showwarning("Permissão", aviso))

        self.root.protocol("WM_DELETE_WINDOW", self.fechar)
        self.root.after(50, self._loop_ui)

    # ---- montagem ---------------------------------------------------------
    def _montar(self):
        pad = {"padx": 8, "pady": 4}
        r = self.root

        topo = ttk.Frame(r)
        topo.pack(fill="x", **pad)
        self.var_status = tk.StringVar(value="Iniciando...")
        ttk.Label(topo, textvariable=self.var_status, font=(FONTE, 10, "bold")).pack(anchor="w")
        self.nivel = ttk.Progressbar(topo, maximum=1.0, length=600)
        self.nivel.pack(fill="x", pady=(4, 0))
        self.var_nivel = tk.StringVar(value="")
        ttk.Label(topo, textvariable=self.var_nivel, foreground="#666").pack(anchor="w")

        cfgf = ttk.LabelFrame(r, text="Configurações")
        cfgf.pack(fill="x", **pad)

        self.var_modelo = tk.StringVar(value=self.cfg["modelo"])
        self.var_disp = tk.StringVar(value=self.cfg["dispositivo"])
        self.var_idioma = tk.StringVar(value=self.cfg["idioma"])
        self.var_tecla1 = tk.StringVar(value=self.cfg["tecla_digitar"])
        self.var_tecla2 = tk.StringVar(value=self.cfg["tecla_fila"])
        self.var_sens = tk.DoubleVar(value=self.cfg["sensibilidade"])
        self.var_sil = tk.IntVar(value=self.cfg["silencio_ms"])
        self.var_ruido = tk.BooleanVar(value=self.cfg["reduzir_ruido"])
        self.var_pont = tk.BooleanVar(value=self.cfg["remover_pontuacao"])
        self.var_min = tk.BooleanVar(value=self.cfg["minusculas"])
        self.var_enter = tk.BooleanVar(value=self.cfg["enter_apos"])
        self.var_dica = tk.StringVar(value=self.cfg["dica"])

        g = ttk.Frame(cfgf)
        g.pack(fill="x", padx=6, pady=4)
        ttk.Label(g, text="Modelo:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(g, textvariable=self.var_modelo, width=10, state="readonly",
                     values=["base.en", "small.en", "medium.en", "small", "medium", "large-v3"]).grid(row=0, column=1, sticky="w")
        ttk.Label(g, text="Processar em:").grid(row=0, column=2, sticky="w", padx=(12, 0))
        ttk.Combobox(g, textvariable=self.var_disp, width=6, state="readonly",
                     values=["cpu", "cuda"]).grid(row=0, column=3, sticky="w")
        ttk.Label(g, text="Idioma:").grid(row=0, column=4, sticky="w", padx=(12, 0))
        ttk.Combobox(g, textvariable=self.var_idioma, width=6, state="readonly",
                     values=["en", "pt", "es", "fr", "auto"]).grid(row=0, column=5, sticky="w")
        ttk.Button(g, text="Recarregar modelo", command=self.trocar_modelo).grid(row=0, column=6, padx=(12, 0))

        ttk.Label(g, text="Tecla: digitar selecionado").grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Entry(g, textvariable=self.var_tecla1, width=12, state="readonly").grid(row=1, column=2, sticky="w", pady=(6, 0))
        ttk.Button(g, text="Definir", command=lambda: self.capturar_tecla("tecla_digitar")).grid(row=1, column=3, sticky="w", pady=(6, 0))
        ttk.Label(g, text="Tecla: próximo da fila").grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Entry(g, textvariable=self.var_tecla2, width=12, state="readonly").grid(row=2, column=2, sticky="w")
        ttk.Button(g, text="Definir", command=lambda: self.capturar_tecla("tecla_fila")).grid(row=2, column=3, sticky="w")

        ttk.Label(g, text="Limiar acima do chiado (x):").grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Scale(g, from_=1.5, to=8.0, variable=self.var_sens, command=lambda _v: self._aplicar()).grid(
            row=3, column=2, columnspan=2, sticky="we", pady=(6, 0))
        self.lbl_sens = ttk.Label(g, text="")
        self.lbl_sens.grid(row=3, column=4, sticky="w", pady=(6, 0))
        ttk.Label(g, text="Silêncio que encerra a frase (ms):").grid(row=4, column=0, columnspan=2, sticky="w")
        ttk.Spinbox(g, from_=300, to=3000, increment=100, textvariable=self.var_sil, width=7,
                    command=self._aplicar).grid(row=4, column=2, sticky="w")

        ttk.Label(g, text="Dica de vocabulário:").grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))
        e = ttk.Entry(g, textvariable=self.var_dica, width=45)
        e.grid(row=5, column=2, columnspan=5, sticky="we", pady=(6, 0))
        e.bind("<FocusOut>", lambda _e: self._aplicar())

        ch = ttk.Frame(cfgf)
        ch.pack(fill="x", padx=6, pady=(0, 6))
        for txt, var in (("Reduzir chiado", self.var_ruido), ("Remover pontuação",
                         self.var_pont), ("Minúsculas", self.var_min), ("Enter após digitar", self.var_enter)):
            ttk.Checkbutton(ch, text=txt, variable=var, command=self._aplicar).pack(side="left", padx=(0, 12))

        bt = ttk.Frame(r)
        bt.pack(fill="x", **pad)
        self.btn_escuta = ttk.Button(bt, text="Pausar escuta", command=self.alternar_escuta)
        self.btn_escuta.pack(side="left")
        ttk.Button(bt, text="Abrir histórico (.txt)", command=self.abrir_historico).pack(side="left", padx=6)
        ttk.Button(bt, text="Copiar selecionado", command=self.copiar).pack(side="left")
        ttk.Button(bt, text="Limpar lista", command=self.limpar).pack(side="left", padx=6)

        lf = ttk.LabelFrame(r, text="O que foi ouvido (clique para escolher o que a tecla vai digitar)")
        lf.pack(fill="both", expand=True, **pad)
        self.lista = tk.Listbox(lf, font=(FONTE, 12), activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(lf, command=self.lista.yview)
        self.lista.configure(yscrollcommand=sb.set)
        self.lista.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.lista.bind("<<ListboxSelect>>", self._on_sel)

        self._aplicar(salvar=False)

    # ---- config -----------------------------------------------------------
    def _aplicar(self, salvar=True):
        try:
            sil = int(self.var_sil.get())
        except Exception:
            sil = self.cfg["silencio_ms"]
        self.cfg.update({
            "idioma": self.var_idioma.get(),
            "sensibilidade": round(float(self.var_sens.get()), 1),
            "silencio_ms": sil,
            "reduzir_ruido": bool(self.var_ruido.get()),
            "remover_pontuacao": bool(self.var_pont.get()),
            "minusculas": bool(self.var_min.get()),
            "enter_apos": bool(self.var_enter.get()),
            "dica": self.var_dica.get().strip(),
        })
        self.lbl_sens.configure(text=f"{self.cfg['sensibilidade']:.1f}x")
        if salvar:
            salvar_cfg(self.cfg)

    def trocar_modelo(self):
        self.cfg["modelo"] = self.var_modelo.get()
        self.cfg["dispositivo"] = self.var_disp.get()
        self._aplicar()
        self.transcritor.recarregar.set()

    # ---- teclas -----------------------------------------------------------
    def registrar_teclas(self):
        try:
            self.teclado.registrar({self.cfg["tecla_digitar"]: self._tecla_digitar,
                                    self.cfg["tecla_fila"]: self._tecla_fila})
        except Exception as e:
            self.ui(("erro", f"Não consegui registrar as teclas: {e}"))
        self.var_tecla1.set(self.teclado.nome(self.cfg["tecla_digitar"]))
        self.var_tecla2.set(self.teclado.nome(self.cfg["tecla_fila"]))

    def capturar_tecla(self, qual):
        self.var_status.set("Pressione a tecla (ou combinação) desejada...")
        self.teclado.capturar(lambda hk: self.ui(("tecla", qual, hk)))

    def _tecla_digitar(self):
        with self.lock:
            if not self.itens:
                return
            i = self.sel_idx if self.sel_idx is not None else len(self.itens) - 1
        self._digitar(i)

    def _tecla_fila(self):
        with self.lock:
            if self.fila_idx >= len(self.itens):
                return
            i = self.fila_idx
            self.fila_idx += 1
        self._digitar(i)

    def _digitar(self, i):
        def t():
            with self.lock:
                texto = self.itens[i]["texto"]
                self.itens[i]["digitado"] = True
            time.sleep(0.25)  # espera a tecla de atalho ser solta
            self.teclado.digitar(texto, self.cfg["enter_apos"])
            self.ui(("marcar", i))
        threading.Thread(target=t, daemon=True).start()

    # ---- itens ------------------------------------------------------------
    def adicionar(self, texto):
        hora = datetime.datetime.now().strftime("%H:%M:%S")
        with self.lock:
            self.itens.append({"texto": texto, "hora": hora, "digitado": False})
            i = len(self.itens) - 1
            self.sel_idx = None  # volta a seguir o último
        try:
            with open(HIST_PATH, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.date.today()} {hora}] {texto}\n")
        except Exception:
            pass
        self.ui(("item", i))

    def _rotulo(self, i):
        it = self.itens[i]
        marca = "✓ " if it["digitado"] else "   "
        return f"{marca}{i + 1:>3}. [{it['hora']}]  {it['texto']}"

    def _on_sel(self, _e=None):
        s = self.lista.curselection()
        if s:
            with self.lock:
                self.sel_idx = s[0] if s[0] != len(self.itens) - 1 else None

    def copiar(self):
        s = self.lista.curselection()
        if s:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.itens[s[0]]["texto"])

    def limpar(self):
        with self.lock:
            self.itens.clear()
            self.sel_idx = None
            self.fila_idx = 0
        self.lista.delete(0, "end")

    def abrir_historico(self):
        if not os.path.exists(HIST_PATH):
            open(HIST_PATH, "a", encoding="utf-8").close()
        try:
            if IS_MAC:
                subprocess.Popen(["open", HIST_PATH])
            else:
                os.startfile(HIST_PATH)
        except Exception:
            messagebox.showinfo("Histórico", HIST_PATH)

    # ---- escuta -----------------------------------------------------------
    def iniciar_escuta(self):
        self.escuta = Escuta(self)
        self.escuta.start()
        self.btn_escuta.configure(text="Pausar escuta")

    def alternar_escuta(self):
        if self.escuta and self.escuta.is_alive():
            self.escuta.parar.set()
            self.escuta = None
            self.btn_escuta.configure(text="Retomar escuta")
            self.var_status.set("⏸️ Escuta pausada")
            self.nivel["value"] = 0
        else:
            self.iniciar_escuta()

    # ---- loop da interface ------------------------------------------------
    def ui(self, msg):
        self.uiq.put(msg)

    def _loop_ui(self):
        try:
            while True:
                m = self.uiq.get_nowait()
                tipo = m[0]
                if tipo == "status":
                    self.var_status.set(m[1])
                elif tipo == "erro":
                    self.var_status.set("⚠️ " + m[1])
                elif tipo == "nivel":
                    rms, lim = m[1], m[2]
                    self.nivel["value"] = min(1.0, rms / max(lim * 2, 1e-6))
                    self.var_nivel.set(f"nível {rms:.4f}  |  limiar de fala {lim:.4f}")
                elif tipo == "item":
                    i = m[1]
                    self.lista.insert("end", self._rotulo(i))
                    self.lista.selection_clear(0, "end")
                    self.lista.selection_set(i)
                    self.lista.see(i)
                    self.var_status.set(f"✅ Ouvido: \"{self.itens[i]['texto']}\"  "
                                        f"({self.teclado.nome(self.cfg['tecla_digitar'])} para digitar)")
                elif tipo == "marcar":
                    i = m[1]
                    if i < self.lista.size():
                        sel = self.lista.curselection()
                        self.lista.delete(i)
                        self.lista.insert(i, self._rotulo(i))
                        for s in sel:
                            self.lista.selection_set(s)
                elif tipo == "tecla":
                    qual, hk = m[1], m[2]
                    self.cfg[qual] = hk
                    salvar_cfg(self.cfg)
                    self.registrar_teclas()
                    self.var_status.set(f"Tecla definida: {self.teclado.nome(hk)}")
                elif tipo == "escuta_parou":
                    self.escuta = None
                    self.btn_escuta.configure(text="Retomar escuta")
        except queue.Empty:
            pass
        self.root.after(50, self._loop_ui)

    def fechar(self):
        self._aplicar()
        if self.escuta:
            self.escuta.parar.set()
        self.teclado.parar()
        self.transcritor.q.put(None)
        self.root.destroy()

    def rodar(self):
        self.root.mainloop()


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().rodar()
