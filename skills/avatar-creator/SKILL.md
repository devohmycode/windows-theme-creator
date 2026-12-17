---
name: avatar-creator
description: Prepare square Windows account pictures and circular avatar crops at multiple sizes from local photos, artwork or icons. Preview framing and transparent edges without changing accounts.
---

# Avatar Creator

Use Python 3.10+ and Pillow. Use the installed scripts directory for S.
Inspect the image upright. Identify the important region, such as a face,
emblem or silhouette, and supply its tight bounding rectangle as normalized
left, top, right, bottom coordinates. Ask only if the intended subject is
ambiguous. For transparent PNG or ICO artwork, omit the rectangle to preserve
the entire visible shape. On opaque images this fallback protects the whole frame.

```text
python S/avatar.py plan --source Portrait.png --subject 0.3,0.2,0.7,0.65 --output Study/Avatar
python S/avatar.py build --source Portrait.png --subject 0.3,0.2,0.7,0.65 --output Study/Avatar
python S/avatar.py check Study/Avatar
```

Substitute the measured coordinates and a new folder. Use `--margin 0.07` for
a seven percent inset on each side of the circle. An edge subject may need
padding. Supply `--theme FILE` with optional `--mode light|dark` to use the
profile canvas or override with `--background "#202020"`. Inspect the planned
padding and any upscaled sizes. Set `--sizes 32,64,128,256` for a custom list.

Review index.html at the smallest size and on light and dark backgrounds.
Return the gallery, square files for account pickers and transparent circles
for clients that display PNG transparency. Explain if padding or upscaling was
needed. Keep source images local and do not change the active account.
