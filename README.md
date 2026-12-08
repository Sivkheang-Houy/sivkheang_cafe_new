# Café website, Standard package

Public page in English and Khmer: menu with prices, photo gallery, Google Map, Telegram and Facebook links.
Owner panel at /admin: edit prices, mark items sold out, add or edit items, upload photos, change shop info, manage the gallery.

## 1. Move your old photos and logo in
- Copy your old `static/images` photos into this project's `static/images` folder.
- Copy your logo file (for example `logo.png`) into this project's `static` folder.
  (Later the owner can change both from the admin page.)

## 2. Set the owner password
Create a file named `admin_password.txt` next to `app.py`. Type the password inside it (nothing else) and save.
Never upload this file to GitHub. It is already listed in `.gitignore`.

## 3. Run on your computer (Windows)
    pip install flask
    python app.py
Website: http://127.0.0.1:5000        Owner panel: http://127.0.0.1:5000/admin

## 4. Where things are
- `settings.json`  : shop name, hours, phone, links (created when the owner first saves Shop info)
- `menu.json`      : the menu (edited by the owner panel, or by hand)
- `static/images/` : menu photos        `static/gallery/` : gallery photos
- `app.py`, `templates/`, `static/style.css` : the code and design

## 5. Hosting: read this
The owner panel saves changes as files on the server.
- **Render free plan:** files are erased every time the site restarts, sleeps or redeploys, so the owner's edits and uploads are LOST.
  Render only keeps files on paid plans with a persistent disk.
- **PythonAnywhere free plan:** files are kept, so the owner panel works. Upload this folder, add `admin_password.txt`,
  and point the web app's WSGI file at `app.py` (`from app import app as application`).
- Do not put this project in a PUBLIC GitHub repository with passwords inside it.
