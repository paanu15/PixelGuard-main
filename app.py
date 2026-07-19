import os
import webbrowser
import io
import contextlib
from flask import Flask, render_template_string, request, url_for
from main import compute_image_hash, extract_metadata, perform_pixel_comparison

app = Flask(__name__)
APP_ROOT = os.path.dirname(os.path.abspath(__file__))
IMAGES_DIR = os.path.join(APP_ROOT, "images")

BASE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PixelGuard Web</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 0; padding: 24px; background: #0b1220; color: #e7edf8; }
    .container { max-width: 860px; margin: auto; }
    a, button { color: #80d4ff; }
    a:hover, button:hover { color: #d2f3ff; }
    header { margin-bottom: 24px; }
    nav a { margin-right: 16px; }
    section { background: #141b2f; border: 1px solid #27314e; border-radius: 12px; padding: 20px; margin-top: 16px; }
    label { display: block; margin-top: 12px; }
    select, input[type=text], textarea { width: 100%; padding: 10px; margin-top: 6px; border-radius: 8px; border: 1px solid #33415b; background: #0f1728; color: #f8fcff; }
    input[type=submit] { margin-top: 16px; padding: 10px 18px; border-radius: 8px; border: none; background: #2867ff; color: white; cursor: pointer; }
    .result { white-space: pre-wrap; background: #07101f; padding: 16px; border-radius: 10px; border: 1px solid #2e4a81; margin-top: 18px; }
    .notice { color: #b6e0ff; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>PixelGuard Web</h1>
      <p class="notice">Use the web interface to generate hashes and compare images from the project's <code>images/</code> directory.</p>
      <nav>
        <a href="{{ url_for('home') }}">Home</a>
        <a href="{{ url_for('generate_hash') }}">Generate Hash</a>
        <a href="{{ url_for('compare_hash') }}">Compare Hash</a>
        <a href="{{ url_for('compare_images') }}">Compare Images</a>
      </nav>
    </header>
    {{ body|safe }}
  </div>
</body>
</html>"""


def get_image_choices():
    if not os.path.isdir(IMAGES_DIR):
        return []
    return sorted(
        [f for f in os.listdir(IMAGES_DIR)
         if os.path.isfile(os.path.join(IMAGES_DIR, f)) and f.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp'))]
    )


def render_page(body):
    return render_template_string(BASE_TEMPLATE, body=body)


@app.route('/')
def home():
    choices = get_image_choices()
    body = f"""
    <section>
      <h2>Welcome</h2>
      <p>PixelGuard Web lets you inspect and compare images using the same algorithms as the CLI tool.</p>
      <p>Available images in <code>images/</code>:</p>
      <ul>{''.join(f'<li>{image}</li>' for image in choices) if choices else '<li>No images found.</li>'}</ul>
      <p>Use the navigation links above to generate hashes or compare images.</p>
    </section>
    """
    return render_page(body)


@app.route('/hash', methods=['GET', 'POST'])
def generate_hash():
    choices = get_image_choices()
    result = ''
    if request.method == 'POST':
        filename = request.form.get('image')
        if filename:
            path = os.path.join(IMAGES_DIR, filename)
            if os.path.exists(path):
                image_hash = compute_image_hash(path)
                result = f'SHA-256 for {filename}:\n{image_hash}'
            else:
                result = 'Image not found.'
    body = f"""
    <section>
      <h2>Generate Image Hash</h2>
      <form method="post">
        <label>Select image:</label>
        <select name="image">{''.join(f'<option value="{image}">{image}</option>' for image in choices)}</select>
        <input type="submit" value="Generate Hash">
      </form>
      {f'<div class="result">{result}</div>' if result else ''}
    </section>
    """
    return render_page(body)


@app.route('/compare-hash', methods=['GET', 'POST'])
def compare_hash():
    choices = get_image_choices()
    result = ''
    if request.method == 'POST':
        filename = request.form.get('image')
        stored_hash = request.form.get('stored_hash', '').strip()
        if filename and stored_hash:
            path = os.path.join(IMAGES_DIR, filename)
            if os.path.exists(path):
                suspect_hash = compute_image_hash(path)
                if suspect_hash == stored_hash:
                    status = 'No tampering detected. The suspect image matches the stored hash.'
                else:
                    status = 'Tampering detected! The suspect image does NOT match the stored hash.'
                result = f"Stored hash:\n{stored_hash}\n\nSuspect hash:\n{suspect_hash}\n\n{status}"
            else:
                result = 'Image not found.'
    body = f"""
    <section>
      <h2>Compare Suspect Image with Stored Hash</h2>
      <form method="post">
        <label>Select suspect image:</label>
        <select name="image">{''.join(f'<option value="{image}">{image}</option>' for image in choices)}</select>
        <label>Stored original hash:</label>
        <textarea name="stored_hash" rows="3" placeholder="Paste the stored SHA-256 hash"></textarea>
        <input type="submit" value="Compare Hash">
      </form>
      {f'<div class="result">{result}</div>' if result else ''}
    </section>
    """
    return render_page(body)


def compare_metadata_results(meta1, meta2):
    keys = ['Format', 'Dimensions', 'File Size']
    differences = []
    for key in keys:
        if meta1.get(key) != meta2.get(key):
            differences.append(f'{key}: Original = {meta1.get(key)}, Suspect = {meta2.get(key)}')
    return differences


@app.route('/compare-images', methods=['GET', 'POST'])
def compare_images():
    choices = get_image_choices()
    result = ''
    if request.method == 'POST':
        original = request.form.get('original')
        suspect = request.form.get('suspect')
        if original and suspect:
            original_path = os.path.join(IMAGES_DIR, original)
            suspect_path = os.path.join(IMAGES_DIR, suspect)
            if os.path.exists(original_path) and os.path.exists(suspect_path):
                original_meta = extract_metadata(original_path)
                suspect_meta = extract_metadata(suspect_path)
                diff = compare_metadata_results(original_meta, suspect_meta)
                if diff:
                    result = 'Metadata mismatch detected:\n' + '\n'.join(diff)
                else:
                    original_hash = compute_image_hash(original_path)
                    suspect_hash = compute_image_hash(suspect_path)
                    if original_hash == suspect_hash:
                        result = 'No tampering detected. The images are identical.\nHash: ' + original_hash
                    else:
                        buffer = io.StringIO()
                        with contextlib.redirect_stdout(buffer):
                            perform_pixel_comparison(original_path, suspect_path)
                        pixel_output = buffer.getvalue().strip()
                        result = f'Hash mismatch detected.\nOriginal hash: {original_hash}\nSuspect hash: {suspect_hash}\n\n{pixel_output}'
            else:
                result = 'One or both images were not found.'
    body = f"""
    <section>
      <h2>Compare Two Images</h2>
      <form method="post">
        <label>Select original image:</label>
        <select name="original">{''.join(f'<option value="{image}">{image}</option>' for image in choices)}</select>
        <label>Select suspect image:</label>
        <select name="suspect">{''.join(f'<option value="{image}">{image}</option>' for image in choices)}</select>
        <input type="submit" value="Compare Images">
      </form>
      {f'<div class="result">{result}</div>' if result else ''}
    </section>
    """
    return render_page(body)


if __name__ == '__main__':
    try:
        webbrowser.open('http://127.0.0.1:5000')
    except Exception:
        pass
    app.run(host='127.0.0.1', port=5000, debug=True)
