import os
import json
import time
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv
from elevenlabs import ElevenLabs, play, save
from elevenlabs.client import ElevenLabs as ElevenLabsClient

load_dotenv()
API_KEY = os.getenv("ELEVEN_API_KEY")
if not API_KEY:
    raise ValueError("Chưa set ELEVEN_API_KEY trong .env")

client = ElevenLabsClient(api_key=API_KEY)

# -------------- STT --------------
def stt_with_diarization(
    audio_path: str,
    output_json: str | None = None,
    speaker_map: dict[str, str] | None = None,
):
    """
    Trả về transcript có timestamp & diarization 2 nhân vật.
    speaker_map ví dụ: {"0": "nhân viên", "1": "khách hàng"}
    """
    if speaker_map is None:
        speaker_map = {"0": "nhân_viên", "1": "khách_hàng"}

    # 1. Upload file
    print("⏳ Uploading audio…")
    with open(audio_path, "rb") as f:
        upload_resp = client.files.create(file=f)
    file_id = upload_resp.id
    print(f"✅ Uploaded ID: {file_id}")

    # 2. Tạo transcription job
    job = client.transcriptions.create(
        file_id=file_id,
        model_id="scribe_v1",
        diarization=True,
        language_code="vi",  # đổi nếu cần
    )
    job_id = job.id
    print("⏳ Transcribing…")

    # 3. Chờ hoàn thành
    while True:
        status = client.transcriptions.get(job_id).status
        if status == "completed":
            break
        if status == "failed":
            raise RuntimeError("Transcription failed")
        time.sleep(2)

    # 4. Lấy kết quả
    result = client.transcriptions.get_result(job_id)
    words = result.words  # list[Word]

    # 5. Gom thành đoạn theo speaker
    segments = []
    current_speaker = None
    buffer = []
    start = 0.0

    for w in words:
        if w.speaker != current_speaker:
            if buffer:
                segments.append(
                    {
                        "speaker": speaker_map.get(
                            current_speaker, f"speaker_{current_speaker}"
                        ),
                        "start": start,
                        "end": buffer[-1].end,
                        "text": " ".join(buffer),
                    }
                )
            current_speaker = w.speaker
            buffer = [w.text]
            start = w.start
        else:
            buffer.append(w.text)

    if buffer:  # flush cuối
        segments.append(
            {
                "speaker": speaker_map.get(
                    current_speaker, f"speaker_{current_speaker}"
                ),
                "start": start,
                "end": buffer[-1].end if isinstance(buffer[-1], str) else words[-1].end,
                "text": " ".join(buffer),
            }
        )

    payload = {"segments": segments}
    if output_json:
        Path(output_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2))
        print(f"✅ Saved transcript → {output_json}")
    return payload


# -------------- TTS --------------
def tts_elevenlabs(
    text: str,
    voice_id: str = "VR6AewLTigWG4xSOukaG",  # Rachel (mặc định)
    model_id: str = "eleven_multilingual_v2",
    output_mp3: str = "output.mp3",
):
    """
    Chuyển văn bản → file âm thanh MP3.
    voice_id có thể lấy từ https://api.elevenlabs.io/v1/voices
    """
    audio = client.generate(
        text=text,
        voice=voice_id,
        model=model_id,
    )
    save(audio, output_mp3)
    print(f"✅ Saved TTS → {output_mp3}")
    return output_mp3


# -------------- DEMO --------------
if __name__ == "__main__":
    # Ví dụ STT
    transcript = stt_with_diarization(
        audio_path="/home/baobao/Projects/VoiceAI/test_folder/voice_test/video_in-19006418-0326141938-20250913-014409-1757727849.406866.wav",
        output_json="transcript.json",
    )
    print(json.dumps(transcript, ensure_ascii=False, indent=2))

    # Ví dụ TTS
    tts_elevenlabs("Xin chào quý khách, tôi có thể giúp gì cho bạn?", output_mp3="nv.mp3")
    tts_elevenlabs("Tôi muốn đặt lịch khám!", voice_id="pNInz6obpgDQGcFmaJgB", output_mp3="kh.mp3")