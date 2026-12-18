"""Local desktop preview and controls. The desktop itself is never captured."""
import base64
import io
from pathlib import Path
import subprocess
import sys
import uuid

from PIL import Image, ImageDraw, ImageFont, ImageOps

import desktop_series as ds


def background(env):
    primary = next((d for d in env["displays"] if d["primary"]), {})
    size = primary.get("width", 1920), primary.get("height", 1080)
    papers = env["wallpapers"]
    paper = next((p for p in papers if (p.get("rect") or {}).get("x") == 0),
                 papers[0] if papers else {})
    if paper.get("path"):
        try:
            with Image.open(paper["path"]) as img:
                return ImageOps.fit(img.convert("RGB"), size, Image.Resampling.LANCZOS)
        except OSError:
            pass
    return Image.new("RGB", size, env["background"].get("color") or "#204358")


def render(base, rows, choices, icons, size):
    image = base.copy()
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("segoeui.ttf", max(13, size // 4))
    except OSError:
        font = ImageFont.load_default()
    step = size + 48
    count = max(1, (image.height - 60) // step)
    for i, row in enumerate(rows):
        path = Path(row["target"])
        name = choices.get(path)
        location = icons.get(name)
        x, y = 16 + (i // count) * (size + 58), 16 + (i % count) * step
        try:
            src = location or io.BytesIO(base64.b64decode(row.get("picture") or ""))
            with Image.open(src) as icon:
                frame = icon.ico.getimage((size, size)) if hasattr(icon, "ico") and (size, size) in icon.ico.sizes() else icon
                tile = frame.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
                image.paste(tile, (x + 12, y), tile)
        except (OSError, ValueError):
            if location:
                raise ValueError(f"Cannot preview {location}")
            draw.rounded_rectangle((x + 12, y, x + size + 12, y + size), 9, "#536578")
        label = path.stem if path.suffix.lower() in (".lnk", ".url") else path.name
        if draw.textlength(label, font) > size + 48:
            while label and draw.textlength(label + "…", font) > size + 48:
                label = label[:-1]
            label += "…"
        draw.text((x + 12 + size // 2, y + size + 4), label, font=font, anchor="mt",
                  fill="white", stroke_width=2, stroke_fill="#17232c")
    return image


def launch(root, style, output=None):
    rows = ds.ps("desktop_scan.ps1", "-Pictures")
    env = ds.ps("env_probe.ps1")
    base = background(env)
    size = max(24, min(128, env.get("desktopIconSize") or 48))
    prior = ds.assignments(root)
    icons = ds.catalog(root, style)
    if not icons:
        raise ValueError(f"No ICO files in {style}")
    choices = {Path(r["target"]): ds.suggest(r, icons, prior.get(Path(r["target"]))) for r in rows}
    if output:
        render(base, rows, choices, icons, size).save(output, "PNG")
        return

    import tkinter as tk
    from tkinter import messagebox, ttk
    from PIL import ImageTk

    app = tk.Tk()
    app.title("Windows Theme Creator   /   Desktop icons")
    app.geometry("1190x740")
    app.minsize(910, 560)
    app.configure(bg="#101822")
    app.report_callback_exception = lambda t, e, tb: messagebox.showerror("Desktop icons", str(e))
    config = root / "_source/desktop_sync.json"
    selected = tk.StringVar(value=style)
    before = tk.BooleanVar()
    summary = tk.StringVar()
    sync_text = tk.StringVar()
    body = tk.Frame(app, bg="#101822")
    body.pack(fill="both", expand=True, padx=24, pady=20)
    head = tk.Frame(body, bg="#101822")
    head.pack(fill="x", pady=(0, 18))
    tk.Label(head, text="Desktop icons", font=("Segoe UI Semibold", 21),
             bg="#101822", fg="white").pack(side="left")
    ttk.Combobox(head, values=ds.styles(root), state="readonly", textvariable=selected,
                 width=26).pack(side="right", padx=8)
    ttk.Checkbutton(head, text="Show original", variable=before,
                    command=lambda: repaint()).pack(side="right", padx=12)
    footer = tk.Frame(body, bg="#101822")
    footer.pack(side="bottom", fill="x", pady=(18, 0))
    right = tk.Frame(body, bg="#1c2938", width=350)
    right.pack(side="right", fill="y", padx=(18, 0))
    right.pack_propagate(False)
    tk.Label(right, textvariable=summary, bg="#1c2938", fg="#92e2da",
             font=("Segoe UI Semibold", 11)).pack(anchor="w", padx=14, pady=12)
    scroll = ttk.Scrollbar(right)
    scroll.pack(side="right", fill="y")
    canvas = tk.Canvas(right, bg="#1c2938", highlightthickness=0, yscrollcommand=scroll.set)
    canvas.pack(fill="both", expand=True)
    scroll.config(command=canvas.yview)
    fields = tk.Frame(canvas, bg="#1c2938")
    canvas.create_window(0, 0, anchor="nw", window=fields)
    fields.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    tk.Label(body, text="Primary wallpaper   /   Simulated grid   /   Personal shortcuts and folders",
             bg="#101822", fg="#b1c2d4").pack(side="bottom", anchor="w", pady=6)
    view = tk.Canvas(body, highlightthickness=0, bg="#0b121a")
    view.pack(fill="both", expand=True)
    overrides = {}

    def repaint(*_):
        picture = render(base, rows, {} if before.get() else choices, icons, size)
        w, h = view.winfo_width(), view.winfo_height()
        picture.thumbnail((max(1, w), max(1, h)), Image.Resampling.LANCZOS)
        view.photo = ImageTk.PhotoImage(picture)
        view.delete("all")
        view.create_image(w // 2, h // 2, image=view.photo)
        summary.set(f"{sum(bool(v) for v in choices.values())} selected   ·   {len(rows)} desktop items")

    def change(path, value):
        overrides[path] = choices[path] = value if value in icons else None
        rebuild()

    def rebuild(*_):
        nonlocal icons
        icons = ds.catalog(root, selected.get())
        choices.clear()
        before.set(False)
        for widget in fields.winfo_children():
            widget.destroy()
        for i, row in enumerate(rows):
            path = Path(row["target"])
            name = overrides.get(path, ds.suggest(row, icons, prior.get(path)))
            choices[path] = name if not row["blocked"] and name in icons else None
            tile = tk.Label(fields, bg="#1c2938")
            tile.grid(row=i, column=0, padx=(10, 4), pady=4)
            src = icons.get(choices[path]) or io.BytesIO(base64.b64decode(row.get("picture") or ""))
            try:
                with Image.open(src) as img:
                    tile.photo = ImageTk.PhotoImage(img.convert("RGBA").resize((32, 32), Image.Resampling.LANCZOS))
                    tile.configure(image=tile.photo)
            except OSError:
                tile.configure(text="—", fg="white")
            tk.Label(fields, text=path.name, font=("Segoe UI", 10), bg="#1c2938",
                     fg="white", wraplength=135, justify="left").grid(row=i, column=1, sticky="w", padx=4, pady=8)
            box = ttk.Combobox(fields, state="readonly", width=16,
                               values=["Skip", *sorted(icons, key=str.casefold)])
            box.set(choices[path] or "Skip")
            if row["blocked"]:
                box.set("Read only")
                box.configure(state="disabled")
            box.grid(row=i, column=2, padx=4)
            box.bind("<<ComboboxSelected>>", lambda e, p=path: change(p, e.widget.get()))
        repaint()

    def refresh():
        nonlocal rows, prior, base
        rows = ds.ps("desktop_scan.ps1", "-Pictures")
        prior = ds.assignments(root)
        base = background(ds.ps("env_probe.ps1"))
        rebuild()

    def perform(remove=False):
        if before.get() and not remove:
            before.set(False)
            repaint()
            app.update_idletasks()
        live = {Path(r["target"]): r for r in ds.ps("desktop_scan.ps1") if not r["blocked"]}
        previous = ds.assignments(root)
        items = []
        for row in rows:
            path = Path(row["target"])
            if path not in live or live[path]["kind"] != row["kind"] or row["blocked"]:
                continue
            if remove:
                if previous.get(path, {}).get("desktopSeries"):
                    items.append(ds.request(row))
            elif choices[path]:
                items.append(ds.request(row, icons[choices[path]]))
        results = ds.batch(root, items, remove)
        ready = ds.planned(items, results)
        title = "Restore desktop originals" if remove else f"Apply {selected.get()}"
        if not ready:
            messagebox.showinfo(title, ds.describe(results) or "Nothing to change.")
            return
        if messagebox.askyesno(title, ds.describe(results) + f"\n\nProceed with {len(ready)} changes?"):
            done = ds.batch(root, ready, remove, dry=False)
            messagebox.showinfo(title, ds.describe(done))
            refresh()

    def sync_status():
        settings = ds.running(config)
        sync_text.set(f"Stop sync ({settings['style']})" if settings else "Sync new shortcuts")

    def toggle():
        if ds.running(config):
            ds.save(config, {})
        elif messagebox.askyesno("Sync new shortcuts",
                f"Apply {selected.get()} to new, uniquely matched personal .lnk shortcuts in the background "
                "until sign-out? Existing items and folders stay unchanged. Close this window freely. "
                "Reopen it to stop sync."):
            token = uuid.uuid4().hex
            desktop = ds.known_folder(ds.DESKTOP)
            settings = dict(token=token, style=selected.get(), seen=sorted(ds.links(desktop)))
            ds.save(config, settings)
            try:
                process = subprocess.Popen([Path(sys.executable).with_name("pythonw.exe"), ds.HERE / "desktop_series.py",
                                  "--root", root, "--watch", token], creationflags=subprocess.CREATE_NO_WINDOW)
                ds.save(config, dict(settings, pid=process.pid))
            except OSError:
                ds.save(config, {})
                raise
        sync_status()

    for label, fn in [("Refresh", refresh), ("Restore originals", lambda: perform(True))]:
        ttk.Button(footer, text=label, command=fn).pack(side="left", padx=4)
    ttk.Button(footer, textvariable=sync_text, command=toggle).pack(side="left", padx=4)
    tk.Button(footer, text="Review & apply", command=perform, bg="#91e4d7", fg="#102531",
              font=("Segoe UI Semibold", 11), relief="flat", padx=20, pady=7).pack(side="right")
    selected.trace_add("write", rebuild)
    view.bind("<Configure>", repaint)
    sync_status()
    rebuild()
    app.mainloop()
