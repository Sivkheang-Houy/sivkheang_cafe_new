"""
app.py - Café website, "Standard" package.

For customers (public page, English and Khmer):
    menu with prices, photo gallery, Google Map, Telegram and Facebook links.
For the owner (/admin, password protected):
    edit prices, mark items sold out, add / edit / delete menu items,
    upload photos, change shop info, manage the gallery.

Run on your computer:
    pip install flask
    python app.py          then open http://127.0.0.1:5000
Admin password: create a file named admin_password.txt next to app.py that
contains only your password (or set the ADMIN_PASSWORD environment variable).
Then open http://127.0.0.1:5000/admin
"""
import hmac
import html
import json
import os
import re
import secrets
import time
import uuid
from functools import wraps
from urllib.parse import quote_plus

from flask import (Flask, abort, flash, make_response, redirect, render_template,
                   request, session, url_for)

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")
IMG_DIR = os.path.join(STATIC, "images")
GAL_DIR = os.path.join(STATIC, "gallery")
MENU_FILE = os.path.join(BASE, "menu.json")
SETTINGS_FILE = os.path.join(BASE, "settings.json")
ALLOWED = ("jpg", "jpeg", "png", "webp")
LANGS = ("en", "km")
GROUPS = ("coffee", "snacks")

os.makedirs(IMG_DIR, exist_ok=True)
os.makedirs(GAL_DIR, exist_ok=True)

DEFAULT_SETTINGS = {
    "name": {"en": "Sivkheang Café", "km": ""},
    "tagline": {"en": "Coffee by the cup, and a little something to eat.",
                "km": "កាហ្វេមួយកែវៗ ជាមួយអាហារសម្រន់ឆ្ងាញ់ៗ"},
    "hours": {"en": "Open every day, 7:00 am to 8:00 pm",
              "km": "បើករាល់ថ្ងៃ ម៉ោង ៧:០០ ព្រឹក ដល់ ៨:០០ យប់"},
    "location": {"en": "Phnom Penh", "km": "ភ្នំពេញ"},
    "phone": "08948191",
    "map_query": "Phnom Penh, Cambodia",
    "map_embed": "",
    "telegram": "",
    "facebook": "",
}

# Every fixed word on the public page, in both languages.
UI = {
    "en": {
        "menu": "Menu", "gallery": "Gallery", "visit": "Find us", "everything": "Everything",
        "coffee": "Coffee", "snacks": "Snacks",
        "per_cup": "Price per cup, in US dollars", "each": "Price each, in US dollars",
        "hot": "Hot", "iced": "Iced", "cold": "Cold", "soldout": "Sold out",
        "hours": "Opening hours", "location": "Location", "phone": "Phone",
        "follow": "Follow us", "open_map": "Open in Google Maps", "close": "Close",
        "prices_note": "Prices are in US dollars. Ask at the counter if you would like your drink hot or iced.",
        "map_title": "Map showing where to find us",
    },
    "km": {
        "menu": "ម៉ឺនុយ", "gallery": "រូបភាព", "visit": "ស្វែងរកយើង", "everything": "ទាំងអស់",
        "coffee": "កាហ្វេ", "snacks": "អាហារសម្រន់",
        "per_cup": "តម្លៃក្នុងមួយកែវ គិតជាដុល្លារអាមេរិក", "each": "តម្លៃក្នុងមួយ គិតជាដុល្លារអាមេរិក",
        "hot": "ក្តៅ", "iced": "ទឹកកក", "cold": "ត្រជាក់", "soldout": "អស់ពីស្តុក",
        "hours": "ម៉ោងបើក", "location": "ទីតាំង", "phone": "ទូរស័ព្ទ",
        "follow": "តាមដានយើង", "open_map": "បើកក្នុង Google Maps", "close": "បិទ",
        "prices_note": "តម្លៃគិតជាដុល្លារអាមេរិក។ សូមប្រាប់បុគ្គលិក ប្រសិនបើអ្នកចង់បានភេសជ្ជៈក្តៅ ឬទឹកកក។",
        "map_title": "ផែនទីបង្ហាញទីតាំងរបស់យើង",
    },
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024        # 30 MB per upload request
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 12     # stay logged in 12 hours


# ---------------------------------------------------------------- secrets
def get_secret_key():
    """A random key kept in .secret_key (never share it, it is not uploaded to GitHub)."""
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    path = os.path.join(BASE, ".secret_key")
    try:
        with open(path, encoding="utf-8") as f:
            key = f.read().strip()
            if key:
                return key
    except FileNotFoundError:
        pass
    key = secrets.token_hex(32)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(key)
    except OSError:
        pass
    return key


def admin_password():
    """The admin password comes from the environment or from admin_password.txt, never from the code."""
    pw = os.environ.get("ADMIN_PASSWORD")
    if pw:
        return pw
    try:
        with open(os.path.join(BASE, "admin_password.txt"), encoding="utf-8") as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None


app.secret_key = get_secret_key()


# ---------------------------------------------------------------- files
def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)                                    # all-or-nothing save


def load_menu():
    menu = read_json(MENU_FILE, {})
    for g in GROUPS:
        menu.setdefault(g, [])
    return menu


def load_settings():
    saved = read_json(SETTINGS_FILE, {})
    return {**DEFAULT_SETTINGS, **saved}


def pick(value, lang):
    """Choose the text for a language, falling back to the other one if it is empty."""
    if isinstance(value, str):
        return value
    return value.get(lang) or value.get("en") or value.get("km") or ""


def ext_of(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def find_photo(item_id):
    for ext in ALLOWED:
        name = f"{item_id}.{ext}"
        if os.path.exists(os.path.join(IMG_DIR, name)):
            return name
    return None


def find_logo():
    for ext in ALLOWED + ("svg",):
        name = f"logo.{ext}"
        if os.path.exists(os.path.join(STATIC, name)):
            return name
    return None


def gallery_files():
    names = [n for n in os.listdir(GAL_DIR) if ext_of(n) in ALLOWED]
    return sorted(names, key=lambda n: os.path.getmtime(os.path.join(GAL_DIR, n)))


def looks_like_image(head):
    return (head.startswith(b"\xff\xd8") or head.startswith(b"\x89PNG")
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


def save_image(file_storage, folder, base_name):
    """Check an uploaded picture and save it. Returns the saved file name, or None if it is not a picture."""
    if not file_storage or not file_storage.filename:
        return None
    ext = ext_of(file_storage.filename)
    if ext not in ALLOWED:
        return None
    head = file_storage.stream.read(16)
    file_storage.stream.seek(0)
    if not looks_like_image(head):
        return None
    name = f"{base_name}.{ext}"
    file_storage.save(os.path.join(folder, name))
    return name


# ---------------------------------------------------------------- links
def norm_telegram(value):
    v = (value or "").strip()
    if not v:
        return ""
    if re.match(r"^https?://", v, re.I):
        return v
    v = re.sub(r"^(https?://)?(t\.me/|telegram\.me/)", "", v, flags=re.I).lstrip("@")
    return f"https://t.me/{v}" if re.match(r"^[A-Za-z0-9_+]{3,}$", v) else ""


def norm_facebook(value):
    v = (value or "").strip()
    if not v:
        return ""
    if re.match(r"^https?://", v, re.I):
        return v
    if v.lower().startswith(("javascript:", "data:")):
        return ""
    return "https://" + v if "." in v else f"https://facebook.com/{v}"


def map_src(s):
    """Google Maps embed address. Uses the owner's pasted embed link if there is one."""
    raw = html.unescape((s.get("map_embed") or "").strip())
    m = re.search(r'src="([^"]+)"', raw)
    if m:
        raw = m.group(1)
    if raw.startswith("https://www.google.com/maps/embed"):
        return raw
    q = s.get("map_query") or pick(s["location"], "en") or "Phnom Penh"
    return "https://www.google.com/maps?q=" + quote_plus(q) + "&output=embed"


def map_link(s):
    q = s.get("map_query") or pick(s["location"], "en") or "Phnom Penh"
    return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(q)


# ---------------------------------------------------------------- public site
def get_lang():
    q = request.args.get("lang")
    if q in LANGS:
        return q
    c = request.cookies.get("lang")
    return c if c in LANGS else "en"


@app.route("/")
def home():
    lang = get_lang()
    s = load_settings()
    menu = load_menu()
    items = {g: [{**it, "name": pick(it["name"], lang), "desc": pick(it["desc"], lang),
                  "photo": find_photo(it["id"])} for it in menu[g]] for g in GROUPS}
    shop = {
        "name": pick(s["name"], lang), "tagline": pick(s["tagline"], lang),
        "hours": pick(s["hours"], lang), "location": pick(s["location"], lang),
        "phone": s["phone"], "phone_tel": re.sub(r"[^\d+]", "", s["phone"] or ""),
        "telegram": norm_telegram(s["telegram"]), "facebook": norm_facebook(s["facebook"]),
    }
    resp = make_response(render_template(
        "index.html", lang=lang, ui=UI[lang], shop=shop, items=items, logo=find_logo(),
        gallery=gallery_files(), map_src=map_src(s), map_link=map_link(s)))
    if request.args.get("lang") in LANGS:
        resp.set_cookie("lang", lang, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


# ---------------------------------------------------------------- admin: security
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def check_csrf():
    """Every admin form carries a hidden token, so other websites cannot submit it for you."""
    if request.method == "POST" and request.path.startswith("/admin"):
        expected = session.get("csrf")
        sent = request.form.get("csrf", "")
        if not expected or not hmac.compare_digest(sent, expected):
            abort(400)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapper


@app.errorhandler(413)
def too_big(_):
    return "The upload is too large (30 MB maximum). Go back and use smaller photos.", 413


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    pw = admin_password()
    if request.method == "POST" and pw:
        if hmac.compare_digest(request.form.get("password", "").encode(), pw.encode()):
            session.clear()
            session["admin"] = True
            session.permanent = True
            return redirect(url_for("admin_menu"))
        time.sleep(1)                                        # slows down password guessing
        flash("Wrong password.", "err")
    return render_template("admin_login.html", enabled=bool(pw))


@app.post("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


# ---------------------------------------------------------------- admin: menu
def parse_price(text):
    try:
        v = round(float(str(text).replace("$", "").strip()), 2)
    except ValueError:
        return None
    return v if 0 < v < 10000 else None


def find_item(menu, item_id):
    for g in GROUPS:
        for i, it in enumerate(menu[g]):
            if it["id"] == item_id:
                return g, i, it
    return None, None, None


def make_id(name, menu):
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "item-" + secrets.token_hex(3)
    new_id, n = base, 2
    while find_item(menu, new_id)[0]:
        new_id, n = f"{base}-{n}", n + 1
    return new_id


@app.route("/admin")
@login_required
def admin_menu():
    menu = load_menu()
    rows = {g: [{**it, "label": pick(it["name"], "en"), "photo": find_photo(it["id"])} for it in menu[g]] for g in GROUPS}
    return render_template("admin_menu.html", rows=rows)


@app.post("/admin/quick")
@login_required
def admin_quick():
    """Save every price and sold-out box on the menu list in one click."""
    menu = load_menu()
    bad = 0
    for g in GROUPS:
        for it in menu[g]:
            price = parse_price(request.form.get(f"price_{it['id']}", ""))
            if price is None:
                bad += 1
            else:
                it["price"] = price
            it["soldout"] = f"sold_{it['id']}" in request.form
    write_json(MENU_FILE, menu)
    flash("Saved." if not bad else f"Saved, but {bad} price(s) were not valid numbers and were left unchanged.",
          "ok" if not bad else "err")
    return redirect(url_for("admin_menu"))


def apply_item_form(item, form):
    item["name"] = {"en": form.get("name_en", "").strip()[:80], "km": form.get("name_km", "").strip()[:80]}
    item["desc"] = {"en": form.get("desc_en", "").strip()[:200], "km": form.get("desc_km", "").strip()[:200]}
    item["soldout"] = "soldout" in form
    item["temp"] = [t for t in ("Hot", "Iced", "Cold") if t.lower() in form.getlist("temp")]
    item["icon"] = form.get("icon", "").strip()[:4] or item.get("icon", "")


@app.route("/admin/item/new", methods=["GET", "POST"])
@app.route("/admin/item/<item_id>/edit", methods=["GET", "POST"])
@login_required
def admin_item(item_id=None):
    menu = load_menu()
    group, idx, item = (None, None, None)
    if item_id:
        group, idx, item = find_item(menu, item_id)
        if not item:
            abort(404)
    if request.method == "POST":
        form = request.form
        price = parse_price(form.get("price", ""))
        names = (form.get("name_en", "").strip(), form.get("name_km", "").strip())
        new_group = form.get("category") if form.get("category") in GROUPS else "coffee"
        if not any(names):
            flash("Please type a name in English or Khmer.", "err")
        elif price is None:
            flash("Price must be a number greater than 0, for example 2.50.", "err")
        else:
            if item is None:
                item = {"id": make_id(names[0] or "item", menu)}
            else:
                menu[group].pop(idx)
            item["price"] = price
            apply_item_form(item, form)
            menu[new_group].append(item) if group is None or new_group != group else menu[new_group].insert(idx, item)
            photo = save_image(request.files.get("photo"), IMG_DIR, item["id"])
            if photo:
                for ext in ALLOWED:                          # keep only the newest photo for this item
                    old = os.path.join(IMG_DIR, f"{item['id']}.{ext}")
                    if os.path.exists(old) and not old.endswith(photo):
                        os.remove(old)
            elif request.files.get("photo") and request.files["photo"].filename:
                flash("The photo was not saved. Use a .jpg, .png or .webp picture.", "err")
            write_json(MENU_FILE, menu)
            flash("Item saved.", "ok")
            return redirect(url_for("admin_menu"))
    view = item or {"name": {}, "desc": {}, "price": "", "temp": ["Hot"], "soldout": False}
    return render_template("admin_item.html", item=view, is_new=item is None, group=group or "coffee",
                           photo=find_photo(item["id"]) if item else None)


@app.post("/admin/item/<item_id>/delete")
@login_required
def admin_item_delete(item_id):
    menu = load_menu()
    group, idx, item = find_item(menu, item_id)
    if not item:
        abort(404)
    menu[group].pop(idx)
    write_json(MENU_FILE, menu)
    for ext in ALLOWED:
        p = os.path.join(IMG_DIR, f"{item_id}.{ext}")
        if os.path.exists(p):
            os.remove(p)
    flash("Item deleted.", "ok")
    return redirect(url_for("admin_menu"))


# ---------------------------------------------------------------- admin: shop info
@app.route("/admin/shop", methods=["GET", "POST"])
@login_required
def admin_shop():
    s = load_settings()
    if request.method == "POST":
        f = request.form
        for key in ("name", "tagline", "hours", "location"):
            s[key] = {"en": f.get(f"{key}_en", "").strip()[:200], "km": f.get(f"{key}_km", "").strip()[:200]}
        s["phone"] = f.get("phone", "").strip()[:40]
        s["map_query"] = f.get("map_query", "").strip()[:200]
        s["map_embed"] = f.get("map_embed", "").strip()[:1500]
        s["telegram"] = f.get("telegram", "").strip()[:200]
        s["facebook"] = f.get("facebook", "").strip()[:300]
        logo = request.files.get("logo")
        if logo and logo.filename:
            for ext in ALLOWED + ("svg",):                  # remove the old logo first
                p = os.path.join(STATIC, f"logo.{ext}")
                if os.path.exists(p):
                    os.remove(p)
            if not save_image(logo, STATIC, "logo"):
                flash("The logo was not saved. Use a .jpg, .png or .webp picture.", "err")
        write_json(SETTINGS_FILE, s)
        flash("Shop info saved.", "ok")
        return redirect(url_for("admin_shop"))
    return render_template("admin_shop.html", s=s, logo=find_logo(),
                           tg_ok=bool(norm_telegram(s["telegram"])) or not s["telegram"],
                           fb_ok=bool(norm_facebook(s["facebook"])) or not s["facebook"])


# ---------------------------------------------------------------- admin: gallery
@app.route("/admin/gallery")
@login_required
def admin_gallery():
    return render_template("admin_gallery.html", files=gallery_files())


@app.post("/admin/gallery/upload")
@login_required
def admin_gallery_upload():
    saved = rejected = 0
    for f in request.files.getlist("photos")[:20]:
        if f and f.filename:
            if save_image(f, GAL_DIR, uuid.uuid4().hex[:12]):
                saved += 1
            else:
                rejected += 1
    if saved:
        flash(f"{saved} photo(s) added.", "ok")
    if rejected:
        flash(f"{rejected} file(s) skipped. Use .jpg, .png or .webp pictures.", "err")
    if not saved and not rejected:
        flash("Choose at least one photo first.", "err")
    return redirect(url_for("admin_gallery"))


@app.post("/admin/gallery/delete")
@login_required
def admin_gallery_delete():
    name = request.form.get("file", "")
    if name in gallery_files():                              # only delete real gallery pictures
        os.remove(os.path.join(GAL_DIR, name))
        flash("Photo deleted.", "ok")
    return redirect(url_for("admin_gallery"))


if __name__ == "__main__":
    # reloader_type="stat" avoids the endless "Restarting with watchdog" loop on Windows
    app.run(debug=True, reloader_type="stat")
