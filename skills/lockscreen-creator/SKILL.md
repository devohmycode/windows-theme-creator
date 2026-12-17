---
name: lockscreen-creator
description: Prepare clean Windows lock screen images from a local scene. Protect the main subject from the clock, notifications and status area across screen sizes, with an offline preview and optional theme.json colors.
---

# Lock Screen Creator

Use Python 3.10+ and Pillow. Use the installed scripts directory for S.
Read the local scene visually and estimate a tight rectangle around the entire
important subject, including extremities. Supply left, top, right and bottom
as fractions of the upright image measured from the top left. This is a
human or agent annotation. If the subject is ambiguous, ask what to protect.
Reuse supplied sizes. Offer the centered top clock or lower-left clock when needed.

```text
python S/lockscreen.py plan --source Scene.png --subject 0.64,0.25,0.80,0.83 --sizes 2560x1600,1920x1080 --output Study/Lock
python S/lockscreen.py build --source Scene.png --subject 0.64,0.25,0.80,0.83 --sizes 2560x1600,1920x1080 --output Study/Lock
python S/lockscreen.py check Study/Lock
```

Substitute the measured rectangle. Use the same options for plan and build.
Optional `--layout left` relocates the clock simulation. Use `--theme FILE` and
optional `--mode light|dark` for preview accents and transparent areas. The
default sizes compare 16:10 and 16:9. Use a fresh output folder.

Inspect index.html with Show zones and Clean image. Check the actual subject
and clock contrast at both sizes. Layouts are estimates. Windows version,
language and widgets can shift overlays. If framing fails, try another layout
or source without silently cutting the subject. Images may be darkened under
the simulated clock. No text is burned into exports. Return the preview,
clean PNGs and any limitations. Leave Windows settings untouched.
