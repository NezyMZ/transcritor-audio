# Transcritor de Janela (Mac e Windows)

Escuta o som que sai do computador (por exemplo, o áudio em inglês da página da
escola), detecta quando alguém fala, ignora o chiado, transcreve e **digita o
texto onde o cursor estiver** quando você aperta uma tecla.

## Executáveis prontos (sem instalar Python)
Baixe em **Releases** (ou na aba **Actions** → última execução → *Artifacts*):
- **Windows**: `Transcritor-Windows.zip` → extraia e dê dois cliques em `Transcritor.exe`.
  Se o Windows avisar "O Windows protegeu o computador", clique em **Mais informações → Executar assim mesmo**.
- **Mac**: `Transcritor-Mac-AppleSilicon.zip` (M1/M2/M3/M4) ou `Transcritor-Mac-Intel.zip`.
  Extraia, arraste o **Transcritor** para **Aplicativos** e, na primeira vez, clique com o
  botão direito → **Abrir**. Siga os passos do BlackHole abaixo e libere as permissões
  para o **Transcritor** (não para o Terminal).
  No Mac, as configurações e o histórico ficam em `~/Library/Application Support/Transcritor/`.

Os executáveis são gerados automaticamente pelo GitHub Actions a cada envio para a `main`.
Para publicar uma versão em **Releases**: `git tag v1.0.0 && git push origin v1.0.0`.

### Gerar o executável na sua máquina
- Windows: dois cliques em `build_windows.bat` → `dist\Transcritor\Transcritor.exe`
- Mac: `./build_mac.sh` → `dist/Transcritor.app`

(O `.exe` só pode ser gerado no Windows, e o `.app` só no Mac.)

## Rodando pelo código-fonte

## Mac — preparação (uma vez)
0. **Python 3.12 do python.org** (python.org/downloads/macos → "macOS 64-bit universal2 installer").
   O Python que já vem no Mac tem um defeito e não abre janelas.
1. **BlackHole 2ch** instalado (existential.audio/blackhole).
2. Abra **Configuração de Áudio e MIDI** (Spotlight: "Áudio MIDI").
   - Clique no **+** no canto inferior esquerdo → **Criar Dispositivo de Saída Múltipla**.
   - Marque **Alto-falantes** (ou seu fone) e **BlackHole 2ch**.
     Deixe o alto-falante como "Dispositivo Principal" e ative "Correção de Desvio" no BlackHole.
3. Em **Ajustes do Sistema → Som → Saída**, escolha **Dispositivo de Saída Múltipla**.
   Você continua ouvindo, e o app também. (O volume do Mac não muda nesse modo:
   ajuste-o no próprio player/página.)
4. Dê dois cliques em **`iniciar.command`**. Na primeira vez, o macOS pede permissões
   para o **Terminal**. Libere em **Ajustes do Sistema → Privacidade e Segurança**:
   - **Microfone**: para ler o áudio do BlackHole
   - **Acessibilidade** e **Monitoramento de Entrada**: para as teclas e a digitação
   Depois de liberar, feche o app e abra de novo.
   Se o macOS bloquear o `iniciar.command`, clique nele com o botão direito → **Abrir**.
5. Na primeira vez, o modelo de voz é baixado (cerca de 500 MB).

Quando terminar de usar, volte a saída de som para **Alto-falantes**.

## Windows
Instale o Python 3.10–3.12 (marque "Add Python to PATH") e dê dois cliques em `iniciar.bat`.
Não precisa do BlackHole.

## Como usar
1. Abra a página da escola e deixe o Transcritor aberto ao lado.
2. Quando o áudio tocar, o app transcreve e mostra na lista
   (também fica salvo em `transcricoes.txt`).
3. Clique no campo onde quer o texto e aperte:
   - **F8**: digita o item selecionado da lista (por padrão, o último ouvido).
   - **F9**: digita o próximo da fila, em ordem (bom para ditado de várias palavras).
   - No Mac, talvez seja preciso **fn+F8 / fn+F9**. Você pode trocar as teclas em **Definir**.

## Dicas de precisão
- **Idioma** já vem como **inglês** (`en`) com o modelo **small.en**, que é só de inglês e
  mais preciso. Se quiser mais precisão ainda, use `medium.en` (mais lento).
- **Chiado**: deixe "Reduzir chiado" ligado. Se o app pegar chiado como fala, aumente
  o "Limiar acima do chiado". Se perder palavras baixas, diminua.
- **Dica de vocabulário**: escreva palavras esperadas (ex.: "spelling test: necessary,
  rhythm, Wednesday") para melhorar a grafia.
- **Remover pontuação**: tira o "." que o Whisper coloca em palavras soltas.
- **Silêncio que encerra a frase**: aumente se o app cortar frases no meio.

## Limitação
O app ouve **todo o som do computador**, não só uma janela. Feche músicas e
outros vídeos enquanto usa.
