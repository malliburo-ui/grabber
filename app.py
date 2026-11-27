from flask import Flask, request, jsonify, render_template_string, send_file
from pathlib import Path
import subprocess
import threading
import uuid
app = Flask(__name__)
BASE = Path.home() / "Music" / "Samples"
BASE.mkdir(parents=True, exist_ok=True)
jobs = {}
HTML = """
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>grabber</title>
<style>
* { box-sizing: border-box; }
body {
  margin: 0;
  background: #f4f3ef;
  color: #222;
  font: 15px -apple-system, BlinkMacSystemFont, sans-serif;
  min-height: 100vh;
  display: grid;
  place-items: center;
}
main {
  width: min(520px, calc(100% - 32px));
  padding: 32px;
  background: white;
  border-radius: 18px;
}
h1 {
  font-size: 28px;
  margin: 0 0 8px;
  letter-spacing: -1px;
}
p { color: #777; margin: 0 0 28px; }
label {
  display: block;
  margin: 20px 0 8px;
  font-size: 13px;
  color: #555;
}
input, select, button {
  font: inherit;
  width: 100%;
  border-radius: 9px;
  padding: 13px;
}
input, select {
  border: 1px solid #ddd;
  background: white;
}
button, .download-link {
  display: block;
  text-align: center;
  text-decoration: none;
  border: 0;
  background: #222;
  color: white;
  cursor: pointer;
  margin-top: 22px;
  border-radius: 9px;
  padding: 13px;
  font: inherit;
  width: 100%;
}
button:disabled { opacity: .5; cursor: wait; }
.download-link { background: #287a43; }
#status {
  margin-top: 22px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.small {
  color: #888;
  font-size: 12px;
  margin-top: 24px;
}
</style>
</head>
<body>
<main>
  <h1>grabber</h1>
  <p>Audio downloader for your samples.</p>
  <form id="form">
    <label for="url">Ссылка на видео или трек</label>
    <input id="url" type="url" placeholder="https://..." required>
    <label for="format">Формат аудио</label>
    <select id="format">
      <option value="mp3">MP3 · 320 kbps</option>
      <option value="wav">WAV · без потерь при конвертации</option>
      <option value="original">Original · исходный формат</option>
    </select>
    <button id="submit" type="submit">Скачать аудио</button>
  </form>
  <div id="status" aria-live="polite"></div>
  <div id="result"></div>
  <div class="small">Файлы сохраняются на Mac в ~/Music/Samples</div>
</main>
<script>
const form = document.querySelector('#form');
const button = document.querySelector('#submit');
const statusBox = document.querySelector('#status');
const resultBox = document.querySelector('#result');
form.addEventListener('submit', async (e) => {
  e.preventDefault();
  button.disabled = true;
  resultBox.innerHTML = '';
  statusBox.textContent = 'Добавляем загрузку…';
  try {
    const response = await fetch('/download', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        url: document.querySelector('#url').value.trim(),
        format: document.querySelector('#format').value
      })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Ошибка');
    statusBox.textContent = 'Загружаем аудио и обложку…';
    watchJob(data.id);
  } catch (err) {
    statusBox.textContent = 'Ошибка: ' + err.message;
    button.disabled = false;
  }
});
async function watchJob(id) {
  const timer = setInterval(async () => {
    try {
      const r = await fetch('/status/' + id);
      const j = await r.json();
      statusBox.textContent = j.message || 'Загружаем…';
      if (j.state === 'done' || j.state === 'error') {
        clearInterval(timer);
        button.disabled = false;
        if (j.state === 'done') {
          statusBox.textContent =
            'Готово! Аудиофайл сохранён на Mac.';
          const link = document.createElement('a');
          link.className = 'download-link';
          link.href = '/file/' + id;
          link.textContent = 'Скачать на iPhone';
          resultBox.appendChild(link);
          document.querySelector('#url').value = '';
        }
      }
    } catch (_) {}
  }, 1000);
}
</script>
</body>
</html>
"""
def run_download(job_id, url, fmt):
    try:
        jobs[job_id] = {
            "state": "running",
            "message": "Получаем аудио и обложку…"
        }
        command = [
            "yt-dlp",
            "--no-playlist",
            "--newline",
            "--no-warnings",
            "--embed-thumbnail",
            "-f", "bestaudio/best",
            "-o", str(BASE / f"{job_id}.%(ext)s"),
        ]
        if fmt == "mp3":
            command += [
                "-x",
                "--audio-format", "mp3",
                "--audio-quality", "320K"
            ]
        elif fmt == "wav":
            command += [
                "-x",
                "--audio-format", "wav"
            ]
        command.append(url)
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=3600
        )
        if result.returncode == 0:
            files = [
                p for p in BASE.glob(f"{job_id}.*")
                if not p.name.endswith((".part", ".ytdl"))
                and p.suffix.lower() not in (
                    ".jpg", ".jpeg", ".png", ".webp", ".json"
                )
            ]
            if files:
                output = files[0]
                jobs[job_id] = {
                    "state": "done",
                    "message": "Готово",
                    "filename": output.name
                }
            else:
                jobs[job_id] = {
                    "state": "error",
                    "message": "Файл не найден после загрузки"
                }
        else:
            error_text = (result.stderr or result.stdout or "").strip()
            print("yt-dlp error:", error_text[-3000:])
            jobs[job_id] = {
                "state": "error",
                "message": (
                    "Не удалось скачать аудио. "
                    "Подробности ошибки есть в Terminal."
                )
            }
    except subprocess.TimeoutExpired:
        jobs[job_id] = {
            "state": "error",
            "message": "Истекло время ожидания"
        }
    except Exception as e:
        print("Grabber error:", repr(e))
        jobs[job_id] = {
            "state": "error",
            "message": "Произошла ошибка. Проверь Terminal."
        }
@app.route("/")
def index():
    return render_template_string(HTML)
@app.route("/download", methods=["POST"])
def download():
    data = request.get_json(silent=True) or {}
    url = data.get("url", "").strip()
    fmt = data.get("format", "mp3")
    if not url.startswith(("https://", "http://")):
        return jsonify(error="Вставь корректную ссылку с https://"), 400
    if fmt not in ("mp3", "wav", "original"):
        return jsonify(error="Неизвестный формат"), 400
    job_id = str(uuid.uuid4())
    jobs[job_id] = {
        "state": "queued",
        "message": "В очереди"
    }
    threading.Thread(
        target=run_download,
        args=(job_id, url, fmt),
        daemon=True
    ).start()
    return jsonify(id=job_id)
@app.route("/status/<job_id>")
def status(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify(
            state="error",
            message="Загрузка не найдена"
        ), 404
    return jsonify({
        "state": job["state"],
        "message": job["message"]
    })
@app.route("/file/<job_id>")
def get_file(job_id):
    job = jobs.get(job_id)
    if not job or job["state"] != "done":
        return jsonify(error="Файл ещё не готов"), 404
    filename = job.get("filename")
    if not filename:
        return jsonify(error="Файл не найден"), 404
    path = BASE / filename
    if not path.is_file() or path.parent != BASE:
        return jsonify(error="Файл не найден"), 404
    return send_file(
        path,
        as_attachment=True,
        download_name=path.name,
        conditional=True
    )
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8765, debug=False)