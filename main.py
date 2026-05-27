import os
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import gradio as gr
from mido import Message, MidiFile, MidiTrack


def mapear_nota(posicao, comprimento):
    notas = [60, 62, 64, 65, 67, 69, 71, 72]
    if comprimento <= 0:
        return notas[0]
    zona = int(posicao / (comprimento / len(notas)))
    zona = max(0, min(zona, len(notas) - 1))
    return notas[zona]


def processar_video_e_midi(
    video_path,
    midi_path,
    video_out_path,
    linha_y=None,
    min_area=500,
    release_sec=0.1,
    linha_tolerancia=10,
):
    midi = MidiFile()
    track = MidiTrack()
    midi.tracks.append(track)
    ticks_per_beat = midi.ticks_per_beat
    last_tick = 0

    captura = cv2.VideoCapture(video_path)
    if not captura.isOpened():
        raise ValueError("Nao foi possivel abrir o video.")

    background = cv2.createBackgroundSubtractorMOG2()
    fps = captura.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 0:
        fps = 30
    frame_index = 0
    release_frames = max(1, int(fps * release_sec))
    last_hit_frame = -release_frames
    active_note = None
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    writer = None

    while True:
        ret, frame = captura.read()
        if not ret:
            break

        if writer is None:
            altura, largura = frame.shape[:2]
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(str(video_out_path), fourcc, fps, (largura, altura))
            if linha_y is None:
                linha_y = altura // 2

        mascara = background.apply(frame)
        mascara = cv2.medianBlur(mascara, 5)
        _, mascara = cv2.threshold(mascara, 200, 255, cv2.THRESH_BINARY)
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, kernel, iterations=1)
        contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.line(frame, (0, linha_y), (frame.shape[1], linha_y), (0, 255, 0), 2)

        hit_posicao = None
        hit_area = 0

        for contorno in contornos:
            area = cv2.contourArea(contorno)
            if area < min_area:
                continue

            x, y, w, h = cv2.boundingRect(contorno)
            centro_x = x + w // 2
            centro_y = y + h // 2

            if abs(centro_y - linha_y) <= linha_tolerancia and area > hit_area:
                hit_area = area
                hit_posicao = centro_x

        if hit_posicao is not None:
            last_hit_frame = frame_index
            if active_note is None:
                print(hit_posicao, hit_area)
                nota = mapear_nota(hit_posicao, frame.shape[1])
                tick = int((frame_index / fps) * ticks_per_beat)
                tick = max(tick, last_tick)
                delta = tick - last_tick
                track.append(Message("note_on", note=nota, velocity=64, time=delta))
                last_tick = tick
                active_note = nota
        elif active_note is not None and (frame_index - last_hit_frame) >= release_frames:
            tick = int((frame_index / fps) * ticks_per_beat)
            tick = max(tick, last_tick)
            delta = tick - last_tick
            track.append(Message("note_off", note=active_note, velocity=64, time=delta))
            last_tick = tick
            active_note = None

        writer.write(frame)
        frame_index += 1

    if active_note is not None:
        tick = int((frame_index / fps) * ticks_per_beat)
        tick = max(tick, last_tick)
        delta = tick - last_tick
        track.append(Message("note_off", note=active_note, velocity=64, time=delta))
        last_tick = tick

    captura.release()
    if writer is not None:
        writer.release()
    midi.save(str(midi_path))


def midi_para_audio(midi_path, sf2_path, wav_path):
    sf2_path = Path(sf2_path)
    if not sf2_path.exists():
        raise FileNotFoundError(f"Soundfont nao encontrado: {sf2_path}")
    fluidsynth_bin = os.environ.get("FLUIDSYNTH_BIN")
    if fluidsynth_bin:
        bin_path = Path(fluidsynth_bin)
        if bin_path.is_file():
            bin_path = bin_path.parent
        if bin_path.is_dir():
            os.environ["PATH"] = f"{bin_path}{os.pathsep}{os.environ.get('PATH', '')}"
    fluidsynth = shutil.which("fluidsynth")
    if not fluidsynth:
        raise FileNotFoundError("fluidsynth nao encontrado no PATH.")

    cmd = [
        fluidsynth,
        "-ni",
        "-F",
        str(Path(wav_path)),
        "-r",
        "44100",
        str(sf2_path),
        str(Path(midi_path)),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Falha no fluidsynth: {result.stderr.strip()}")


def juntar_audio_video(video_path, audio_path, output_path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg nao encontrado no PATH.")

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(video_path),
        "-i",
        str(audio_path),
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-shortest",
        str(output_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Falha no ffmpeg: {result.stderr.strip()}")


def resolver_video_path(video_input):
    if isinstance(video_input, dict):
        return video_input.get("name") or video_input.get("path")
    if isinstance(video_input, (list, tuple)):
        for item in video_input:
            if isinstance(item, str) and Path(item).exists():
                return item
        if video_input and isinstance(video_input[0], str):
            return video_input[0]
    if hasattr(video_input, "name") and isinstance(video_input.name, str):
        return video_input.name
    if hasattr(video_input, "path") and isinstance(video_input.path, str):
        return video_input.path
    return video_input


def gerar_musica_do_video(video_path, instrumento):
    video_path = resolver_video_path(video_path)
    if not video_path or not Path(video_path).exists():
        raise ValueError("Video invalido. Envie um arquivo no campo de video.")

    output_dir = Path("outputs")
    output_dir.mkdir(exist_ok=True)
    stamp = int(time.time())
    stem = Path(video_path).stem or "video"

    midi_path = output_dir / f"{stem}_{stamp}.mid"
    video_out_path = output_dir / f"{stem}_{stamp}_processado.mp4"
    wav_path = output_dir / f"{stem}_{stamp}.wav"
    final_path = output_dir / f"{stem}_{stamp}_final.mp4"

    sf2_map = {
        "Piano": "piano.sf2",
        "Violao": "violao.sf2",
        "Synth 8-bit": "synth8bit.sf2",
    }
    sf2_path = sf2_map.get(instrumento, "piano.sf2")

    processar_video_e_midi(video_path, midi_path, video_out_path)
    midi_para_audio(midi_path, sf2_path, wav_path)
    juntar_audio_video(video_out_path, wav_path, final_path)

    return str(final_path)


interface = gr.Interface(
    fn=gerar_musica_do_video,
    inputs=[
        gr.Video(label="Suba seu video"),
        gr.Dropdown(["Piano", "Violao", "Synth 8-bit"], label="Instrumento"),
    ],
    outputs=gr.Video(label="Resultado Final"),
)


if __name__ == "__main__":
    interface.launch()