"""Hand-authored vector motifs in a 100-unit square. No image, font or emblem loader."""
from math import cos, sin, pi

WHITE = "#ffffff"
DARK = "#192238"
PAPER = "url(#paper)"
BLUE = "url(#blue)"
STEEL = "url(#steel)"
HOT = "url(#hot)"
GOLD = "url(#gold)"
LEAF = "url(#leaf)"
INK = "url(#ink)"
RAINBOW = ("#ff424e", "#ff9141", "#ffcf27", "#6dce51", "#00c5bf", "#168afa", "#9d55f1", "#f34ba3")


def path(d, fill):
    return f'<path d="{d}" fill="{fill}" fill-rule="evenodd"/>'


def line(d, color, width=5):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'


def box(x, y, w, h, r, color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>'


def dot(x, y, r, color):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>'


def ring(x, y, r, color, width):
    return f'<circle cx="{x}" cy="{y}" r="{r}" stroke="{color}" stroke-width="{width}" fill="none"/>'


def group(body, transform, opacity=1):
    return f'<g transform="{transform}" opacity="{opacity}">{body}</g>'


def turn(body, angle):
    return group(body, f"rotate({angle} 50 50)")


def place(body, scale, x=50, y=50):
    return group(body, f"translate({x} {y}) scale({scale}) translate(-50 -50)")


def rays(body, count):
    return "".join(turn(body, round(i * 360/count, 3)) for i in range(count))


def cloud(color):
    return path("M28 73C5 73 4 43 23 40C27 12 70 11 74 40C97 40 95 73 74 73Z", color)


def gear(color, teeth=12):
    return rays(box(47, 9, 6, 14, 2, color), teeth) + ring(50, 50, 26, color, 7) + ring(50, 50, 9, color, 5)


def cube(x, y, scale=1):
    body = (path("M50 10L87 29L50 49L13 29Z", "#a9eaff")
            + path("M13 29L50 49V91L13 70Z", "#218cf2")
            + path("M87 29L50 49V91L87 70Z", "#144da8"))
    return place(body, scale, x, y)


def note(color):
    return (path("M31 28L77 17V65H70V34L38 42V74H31Z", color)
            + box(17, 64, 21, 17, 8, color) + box(56, 55, 21, 17, 8, color))


def sun(color):
    return dot(50, 50, 21, color) + rays(line("M50 11V19", color, 6), 8)


def lens(color, cut):
    return (box(13, 30, 74, 49, 10, color) + box(35, 21, 30, 15, 5, color)
            + dot(50, 54, 18, cut) + ring(50, 54, 12, color, 3) + dot(76, 40, 3, cut))


def gearwork(small):
    wheel = gear(PAPER, 9 if small else 16)
    return (dot(50, 50, 42, INK) + ring(50, 50, 39, STEEL, 3)
            + place(wheel, .88) + rays(line("M50 42V30", PAPER, 4), 3))


def monitor():
    return (path("M43 69H57L62 82H38Z", STEEL) + box(31, 80, 38, 5, 2, PAPER)
            + box(9, 18, 82, 55, 6, STEEL) + box(12, 21, 76, 46, 4, INK)
            + box(15, 24, 70, 40, 2, BLUE) + path("M15 64L38 42L50 53L64 36L85 64Z", "#2255aa"))


def clock(small, alarm=False):
    face = dot(50, 50, 40, PAPER) + ring(50, 50, 39, STEEL, 2)
    face += rays(line("M50 15V20", DARK, 3), 4 if small else 12)
    face += line("M34 38L50 50L68 30", DARK, 5) + dot(50, 50, 4, DARK)
    if not small:
        face += line("M50 50L55 79", "#ff613d", 1.6)
    return face if not alarm else place(face, .83) + path("M15 34Q4 10 34 13ZM66 13Q96 10 85 34Z", GOLD)


def symbol(name, color, small=False, stamp=False):
    """Cutouts use the folder face when a symbol is pressed into a folder."""
    w, k = (color, "#66c5f4") if stamp else (PAPER, DARK)
    if name == "Desktop":
        return line("M13 21H87V72H13ZM14 59H86M50 72V82M35 83H65", w, 6) if stamp else monitor()
    if name == "User":
        return dot(50, 35, 17, w) + path("M17 81Q20 55 50 55T83 81Z", w)
    if name in ("Terminal", "PowerShell", "CommandPrompt", "Codex", "OhMyPosh"):
        base = ""
        if name == "PowerShell":
            base = path("M24 20H94L76 80H6Z", BLUE)
        if name == "CommandPrompt":
            base = box(8, 18, 84, 64, 6, STEEL) + box(11, 31, 78, 48, 4, INK)
        if name == "Codex":
            base = cloud(INK)
        sign = line("M26 31L46 49L26 67M51 67H73", "#72ffd6" if name=="OhMyPosh" else WHITE, 7)
        if name=="OhMyPosh":
            return turn(path("M10 28H40L56 50L40 72H10L26 50Z", "#ff67b0"),0) + path("M50 28H72L89 50L72 72H50L66 50Z", "#65dbea")
        return base + place(sign, .72 if base else 1, 49, 53 if name=="CommandPrompt" else 48)
    if name in ("Notepad","Notes","FileText"):
        lines = line("M23 41H77M23 55H77M23 69H61", "#8ba0ba" if name!="FileText" else w, 4)
        if name=="FileText": return lines
        body = box(13, 10, 74, 80, 10, PAPER) + box(13, 10, 74, 20, 7, GOLD) + lines
        if name=="Notepad": body+=turn(box(65, 9, 10, 68, 4, BLUE)+path("M65 76L70 88L75 76Z", DARK), 22)
        return body
    if name in ("Calendar","GoogleCalendar"):
        hue = BLUE if name=="GoogleCalendar" else HOT
        return (box(10, 11, 80, 78, 10, PAPER)+box(10, 11, 80, 21, 8, hue)
                +line("M28 49L39 41V76M52 42H76L59 76", DARK, 7)
                +line("M30 9V19M70 9V19", STEEL, 6))
    if name == "Browser":
        ticks = rays(line("M50 14V19", WHITE, 2), 8 if small else 24)
        return dot(50,50,41,STEEL)+dot(50,50,38,BLUE)+ticks+path("M19 81L44 44L56 56Z",WHITE)+path("M81 19L44 44L56 56Z",HOT)
    if name == "Explorer":
        return (path("M50 0H100V100H57Q49 77 51 58H38Q41 25 50 0Z", PAPER)
                +line("M24 30V42M74 30V42M20 63Q50 88 80 63", DARK, 4))
    if name in ("HyperV","RegistryEditor","WindowsSandbox","UniGetUI"):
        if name=="HyperV":
            return "".join(box(x,18,31,65,5,STEEL)+line(f"M{x+6} 29h19M{x+6} 37h19", DARK,3)+dot(x+15,70,4,LEAF) for x in (15,54))
        if name=="RegistryEditor":
            return cube(32,59,.49)+cube(68,59,.49)+cube(50,30,.49)
        return cube(50,50)+ (path("M22 34L58 15L69 20L33 40V55L22 49Z", GOLD) if name=="UniGetUI" else "")
    if name=="DriveStorage":
        return ring(50,50,29,STEEL,9)+dot(50,50,20,INK)+dot(50,50,8,PAPER)+path("M85 17L61 51L52 44Z",PAPER)
    if name=="DriveSSD":
        return path("M54 7L19 58H45L39 94L83 38H55L65 7Z", GOLD)
    if name=="DriveUSB":
        return box(34,9,32,31,3,STEEL)+box(25,34,50,55,9,INK)+line("M43 19V24M57 19V24", DARK,5)+dot(50,69,6,LEAF)
    if name=="DriveExternal":
        return path("M14 58L50 19L86 58ZM14 68H86V80H14Z", w)
    if name in ("ThisPC","Network","RemoteDesktop"):
        if name=="ThisPC": return monitor()
        if name=="RemoteDesktop": return place(monitor(),.72,35,34)+place(monitor(),.72,64,64)
        return monitor()+dot(28,66,21,LEAF)+line("M10 66H46M28 47Q11 66 28 85Q45 66 28 47", WHITE,3)
    if name=="Settings": return gearwork(small)
    if name=="ControlPanel":
        return "".join(box(13,y,74,10,5,INK)+dot(x,y+5,10,PAPER) for x,y in [(31,20),(68,45),(45,70)])
    if name in ("TaskManager","ResourceMonitor"):
        grid = "" if small else "".join(line(f"M{x} 8V92M8 {x}H92","#294449",1) for x in range(16,90,16))
        if name=="ResourceMonitor": return grid+"".join(box(14+i*16,80-h,10,h,3,LEAF if i<4 else HOT) for i,h in enumerate((25,48,36,65,42)))
        return grid+line("M5 53H20L28 38L36 79L47 13L55 64L67 40L74 53H95","#63f7af",5 if small else 3)
    if name=="Calculator":
        return (box(19,8,62,84,10,INK)+box(26,15,48,16,3,"#b6cdcb")
                +"".join(dot(33+17*i,43+17*j,6,GOLD if i==2 else PAPER) for i in range(3) for j in range(3)))
    if name in ("SnippingTool","Camera"):
        camera=lens(STEEL,INK)+dot(50,54,9,BLUE)+dot(47,51,3,WHITE)
        if name=="Camera": return camera
        return place(camera,.72)+rays(line("M16 32V16H32",DARK,5),4)
    if name=="Photos":
        return "".join(group(box(40,7,20,43,10,c),f"rotate({i*45} 50 50)",.84) for i,c in enumerate(RAINBOW))+dot(50,50,6,WHITE)
    if name=="Store":
        return line("M25 78L60 17M41 17L76 78M14 60H86",w,10)
    if name=="Mail":
        return box(10,23,80,54,7,PAPER)+line("M14 29L50 56L86 29","#718cae",4)
    if name=="MusicPlayer": return note(w)
    if name in ("VideoPlayer","FileVideo","Cubase"):
        return ring(50,50,34,HOT if name=="Cubase" else w,8)+path("M42 31L68 50L42 69Z", HOT if name=="Cubase" else w)
    if name in ("Passwords","Bitwarden"):
        if name=="Bitwarden":return path("M50 9L85 22V47Q82 76 50 92Q18 76 15 47V22ZM50 21V80Q74 66 74 43V30Z",WHITE)
        return line("M32 48V32A18 18 0 0 1 68 32V48",STEEL,10)+box(20,41,60,44,9,GOLD)+dot(50,59,7,DARK)+line("M50 60V72",DARK,5)
    if name=="Contacts":
        return box(13,12,72,76,10,"#ba8658")+place(symbol("User",color),.68)+box(80,24,9,18,3,HOT)+box(80,42,9,18,3,LEAF)+box(80,60,9,18,3,BLUE)
    if name in ("WisprFlow","VoiceRecorder"):
        return "".join(box(11+i*9,50-h/2,6,h,3,RAINBOW[i%8] if name=="WisprFlow" else (HOT if 2<i<6 else PAPER))
                       for i,h in enumerate((12,27,56,35,82,46,25,40,13)))
    if name=="ToDo":
        return box(14,9,72,82,10,PAPER)+"".join(dot(29,30+i*20,6,c)+line(f"M43 {30+i*20}H73",DARK,4) for i,c in enumerate((HOT,BLUE,GOLD)))
    if name=="Paint":
        return path("M51 10C-3 10 0 93 47 89Q60 89 56 74Q53 61 74 61C106 61 88 10 51 10Z",PAPER)+"".join(dot(x,y,8,c) for x,y,c in [(26,57,BLUE),(31,33,LEAF),(52,24,GOLD),(73,37,HOT)])
    if name=="MsiCenter":
        return dot(50,50,41,INK)+line("M20 64A33 33 0 1 1 80 64",WHITE,7)+path("M43 51L78 26L56 62Z",HOT)+dot(50,56,7,HOT)
    if name=="Services":return place(gear(PAPER,10),.69,35,36)+place(gear(STEEL,9),.63,67,67)
    if name in ("TaskScheduler","Clock"):return clock(small,name=="TaskScheduler")
    if name=="EventViewer":return path("M50 9L94 84H6Z",GOLD)+line("M50 35V55",DARK,8)+dot(50,69,5,DARK)
    if name=="DiskCleanup":
        return turn(box(45,5,10,55,4,STEEL)+path("M30 53H70L82 89H18Z",GOLD)+box(28,50,44,12,4,HOT),28)
    if name=="Weather":return place(sun(GOLD),.68,65,35)+place(cloud(PAPER),.94,46,62)
    raise KeyError(name)
