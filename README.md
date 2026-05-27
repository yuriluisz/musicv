# musicv

Gera uma trilha musical a partir do movimento no video e exporta o resultado com audio embutido.

## Requisitos

- Python 3.11+ (recomendado)
- FFmpeg instalado e no PATH
- FluidSynth 2.x (cpp11) instalado e no PATH
- Um arquivo SoundFont `.sf2`

## Instalacao

1) Instale as dependencias Python:

```
pip install -r requirements.txt
```

2) Verifique se FFmpeg e FluidSynth estao no PATH:

```
ffmpeg -version
fluidsynth --version
```

3) Baixe um `.sf2` (ex: um piano) e coloque na mesma pasta do script.
   - Renomeie para `piano.sf2` (ou ajuste o nome no codigo).

## Executar

```
python main.py
```

Abra o link local do Gradio, envie o video e escolha o instrumento.

## Dica para o Windows

Se o `fluidsynth` nao estiver no PATH do terminal do VS Code, voce pode setar a variavel para a sessao atual:

```
$env:FLUIDSYNTH_BIN="C:\\caminho\\para\\fluidsynth\\bin"
python main.py
```

## Licenca

Veja o arquivo [LICENSE](LICENSE).
