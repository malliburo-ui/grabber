from flask import Flask, request, jsonify, render_template_string, send_file
from pathlib import Path
import io, re, sys, tempfile, subprocess
import imageio_ffmpeg
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8192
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
  <div class="small">Тестовая версия: файлы до 4 МБ. Только материалы, которые разрешено скачивать.</div>
</main>
<script>
const form = document.querySelector('#form');
const button = document.querySelector('#submit');
const statusBox = document.querySelector('#status');
form.addEventListener('submit', async (e) => {
  e.preventDefault(); button.disabled = true;
  statusBox.textContent = 'Загружаем и обрабатываем аудио…';
  try {
    const r = await fetch('/download', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({url:document.querySelector('#url').value,format:document.querySelector('#format').value})});
    if (!r.ok) { const d = await r.json().catch(()=>({})); throw new Error(d.error || 'Ошибка сервера'); }
    const blob = await r.blob(); const u = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href=u; a.download=r.headers.get('X-Filename') || 'audio'; a.click(); setTimeout(()=>URL.revokeObjectURL(u),60000);
    statusBox.textContent='Готово!';
  } catch(e) { statusBox.textContent=e.message; } finally {button.disabled=false;}
});
</script></body></html>
"""

@app.get('/')
def index():
    return render_template_string(HTML)

@app.post('/download')
def download():
    data = request.get_json(silent=True) or {}
    url, fmt = data.get('url'), data.get('format')
    if not isinstance(url, str) or not re.fullmatch(r'https://(?:www\.)?youtube\.com/watch\?v=[A-Za-z0-9_-]{11}|https://youtu\.be/[A-Za-z0-9_-]{11}', url):
        return jsonify(error='Для теста нужна прямая ссылка YouTube без дополнительных параметров.'), 400
    if fmt not in ('mp3','wav','original'):
        return jsonify(error='Неизвестный формат'), 400
    try:
        with tempfile.TemporaryDirectory() as folder:
            cmd = [sys.executable, '-m', 'yt_dlp', '--ignore-config', '--no-playlist', '--no-cache-dir', '--socket-timeout', '10', '--retries', '0', '--max-filesize', '8M', '--match-filter', 'duration <= 120', '--ffmpeg-location', imageio_ffmpeg.get_ffmpeg_exe(), '-f', 'bestaudio', '-o', folder+'/audio.%(ext)s']
            if fmt != 'original':
                cmd += ['-x','--audio-format',fmt]
                if fmt == 'mp3': cmd += ['--audio-quality','320K']
            result = subprocess.run(cmd+['--',url], capture_output=True, timeout=45)
            files = [p for p in Path(folder).glob('audio.*') if p.suffix in ('.mp3','.wav','.m4a','.webm','.opus','.ogg','.aac')]
             if result.returncode or not files:

                app.logger.error("yt-dlp exit code: %s", result.returncode)

                app.logger.error("yt-dlp stderr: %s", result.stderr.decode("utf-8", errors="replace"))

                app.logger.error("yt-dlp stdout: %s", result.stdout.decode("utf-8", errors="replace"))

                return jsonify(error='Источник недоступен или запись превышает тестовые ограничения.'), 422
                return jsonify(error='Источник недоступен или запись превышает тестовые ограничения.'), 422
            p = files[0]
            if p.stat().st_size > 4_000_000:
                return jsonify(error='Файл больше 4 МБ. Попробуй короткую запись или Original.'), 413
            response = send_file(io.BytesIO(p.read_bytes()), as_attachment=True, download_name=p.name)
            response.headers['X-Filename'] = p.name
            return response
    except subprocess.TimeoutExpired:
        return jsonify(error='Превышено время обработки.'), 504
    except Exception:
        app.logger.exception('Download failed')
        return jsonify(error='Ошибка обработки на сервере.'), 500
