import math
import skia


def _line(canvas, x1, y1, x2, y2, color, width=8.0):
    p = skia.Paint(
        Color=color,
        Style=skia.Paint.kStroke_Style,
        StrokeWidth=width,
        StrokeCap=skia.Paint.kRound_Cap,
        StrokeJoin=skia.Paint.kRound_Join,
        AntiAlias=True,
    )
    canvas.drawLine(x1, y1, x2, y2, p)


def _draw_stickman(canvas, cx, foot_y, tl, pose="explain", accent=skia.ColorSetARGB(255, 0, 229, 255), scale=1.0):
    canvas.save()
    canvas.translate(cx, foot_y)
    canvas.scale(scale, scale)

    breath = math.sin(tl * 4.2) * 3.0
    # Ground shadow
    canvas.drawOval(skia.Rect(-52, -8, 52, 10), skia.Paint(Color=skia.ColorSetARGB(95, 0, 0, 0), AntiAlias=True))

    hip_y = -105 + breath * 0.4
    sh_y = -215 + breath
    head_y = -268 + breath

    lean = 0.0
    if pose == "shocked":
        lean = -14.0
    elif pose == "explain":
        lean = 6.0
    elif pose == "walk":
        lean = 10.0

    # Legs
    if pose == "walk":
        sw = math.sin(tl * 7.5) * 26.0
        _line(canvas, 0, hip_y, -18 + sw * 0.5, -52, accent, 10)
        _line(canvas, -18 + sw * 0.5, -52, -26 + sw, 0, accent, 10)
        _line(canvas, 0, hip_y, 18 - sw * 0.5, -52, accent, 10)
        _line(canvas, 18 - sw * 0.5, -52, 26 - sw, 0, accent, 10)
    elif pose == "shocked":
        _line(canvas, 0, hip_y, -30, -50, accent, 10)
        _line(canvas, -30, -50, -38, 0, accent, 10)
        _line(canvas, 0, hip_y, 26, -50, accent, 10)
        _line(canvas, 26, -50, 34, 0, accent, 10)
    else:
        _line(canvas, 0, hip_y, -22, -52, accent, 10)
        _line(canvas, -22, -52, -26, 0, accent, 10)
        _line(canvas, 0, hip_y, 22, -52, accent, 10)
        _line(canvas, 22, -52, 26, 0, accent, 10)

    # Torso
    _line(canvas, 0, hip_y, lean, sh_y, accent, 11)

    # Arms
    wave = math.sin(tl * 6.0) * 16.0
    if pose == "shocked":
        _line(canvas, lean, sh_y + 10, lean - 46, sh_y - 26 + wave * 0.4, accent, 9)
        _line(canvas, lean - 46, sh_y - 26 + wave * 0.4, lean - 54, sh_y - 68 + wave * 0.6, accent, 9)
        _line(canvas, lean, sh_y + 10, lean + 48, sh_y - 24 - wave * 0.4, accent, 9)
        _line(canvas, lean + 48, sh_y - 24 - wave * 0.4, lean + 56, sh_y - 66 - wave * 0.6, accent, 9)
    elif pose == "phone":
        _line(canvas, lean, sh_y + 10, lean + 38, sh_y + 42, accent, 9)
        _line(canvas, lean + 38, sh_y + 42, lean + 64, sh_y + 14 + breath * 0.4, accent, 9)
        _line(canvas, lean, sh_y + 10, lean - 28, sh_y + 48, accent, 9)
        _line(canvas, lean - 28, sh_y + 48, lean - 18, sh_y + 82, accent, 9)
        # Glowing phone in hand
        pr = skia.Rect(lean + 54, sh_y - 18 + breath * 0.4, lean + 82, sh_y + 26 + breath * 0.4)
        canvas.drawRoundRect(pr, 5, 5, skia.Paint(Color=skia.ColorSetARGB(255, 16, 28, 48), AntiAlias=True))
        canvas.drawRoundRect(pr, 5, 5, skia.Paint(Color=skia.ColorSetARGB(255, 0, 229, 255), Style=skia.Paint.kStroke_Style, StrokeWidth=3, AntiAlias=True))
    else:
        # Explain / Point right
        _line(canvas, lean, sh_y + 10, lean + 48, sh_y + 26, accent, 9)
        _line(canvas, lean + 48, sh_y + 26, lean + 84, sh_y - 8 + wave * 0.5, accent, 9)
        _line(canvas, lean, sh_y + 10, lean - 34, sh_y + 46, accent, 9)
        _line(canvas, lean - 34, sh_y + 46, lean - 24, sh_y + 86, accent, 9)

    # Head with glow
    hx = lean * 1.15
    canvas.drawCircle(hx, head_y, 44, skia.Paint(Color=skia.ColorSetARGB(45, 0, 229, 255), AntiAlias=True))
    canvas.drawCircle(hx, head_y, 35, skia.Paint(Color=skia.ColorSetARGB(255, 14, 22, 36), AntiAlias=True))
    canvas.drawCircle(hx, head_y, 35, skia.Paint(Color=accent, Style=skia.Paint.kStroke_Style, StrokeWidth=6.5, AntiAlias=True))

    # Eyes & expression
    eye_col = skia.ColorSetARGB(255, 255, 255, 255)
    canvas.drawCircle(hx - 11, head_y - 4, 4.2, skia.Paint(Color=eye_col, AntiAlias=True))
    canvas.drawCircle(hx + 11, head_y - 4, 4.2, skia.Paint(Color=eye_col, AntiAlias=True))
    if pose == "shocked":
        canvas.drawCircle(hx, head_y + 14, 6.5, skia.Paint(Color=skia.ColorSetARGB(255, 255, 77, 90), Style=skia.Paint.kStroke_Style, StrokeWidth=3, AntiAlias=True))
    else:
        arc = skia.Path()
        arc.moveTo(hx - 10, head_y + 11)
        arc.quadTo(hx, head_y + 19, hx + 10, head_y + 11)
        canvas.drawPath(arc, skia.Paint(Color=eye_col, Style=skia.Paint.kStroke_Style, StrokeWidth=3, StrokeCap=skia.Paint.kRound_Cap, AntiAlias=True))

    canvas.restore()


def draw_stickman_scene(canvas, W, sc_obj, tl, draw_ar_text, tf_bold, hb_bold, tf_sub, hb_sub):
    action = (sc_obj.get("stickman_action") or "explain_point").strip().lower()
    cyan = skia.ColorSetARGB(255, 0, 229, 255)
    amber = skia.ColorSetARGB(255, 255, 209, 102)
    red = skia.ColorSetARGB(255, 255, 77, 90)
    green = skia.ColorSetARGB(255, 56, 217, 169)

    # Subtle stage floor
    floor_y = 635
    canvas.drawLine(70, floor_y, W - 70, floor_y, skia.Paint(Color=skia.ColorSetARGB(90, 0, 229, 255), StrokeWidth=2.5, AntiAlias=True))

    if action in ("cleaning_robot", "robot_arms"):
        _draw_stickman(canvas, 200, floor_y, tl, pose="explain", accent=cyan, scale=0.95)
        # Animated home robot with articulated arm
        rx = 450 + math.sin(tl * 2.4) * 55
        ry = floor_y - 14
        canvas.drawRoundRect(skia.Rect(rx - 62, ry - 95, rx + 62, ry - 12), 20, 20, skia.Paint(Color=skia.ColorSetARGB(235, 22, 34, 54), AntiAlias=True))
        canvas.drawRoundRect(skia.Rect(rx - 62, ry - 95, rx + 62, ry - 12), 20, 20, skia.Paint(Color=amber, Style=skia.Paint.kStroke_Style, StrokeWidth=4, AntiAlias=True))
        # Wheels
        canvas.drawCircle(rx - 36, ry - 6, 12, skia.Paint(Color=cyan, AntiAlias=True))
        canvas.drawCircle(rx + 36, ry - 6, 12, skia.Paint(Color=cyan, AntiAlias=True))
        # Sensor eyes
        canvas.drawCircle(rx - 20, ry - 65, 8, skia.Paint(Color=cyan, AntiAlias=True))
        canvas.drawCircle(rx + 20, ry - 65, 8, skia.Paint(Color=cyan, AntiAlias=True))
        # Articulated robotic arm picking up item
        arm_ang = math.sin(tl * 4.5) * 18
        _line(canvas, rx - 55, ry - 52, rx - 105, ry - 75 + arm_ang, amber, 8)
        _line(canvas, rx - 105, ry - 75 + arm_ang, rx - 128, ry - 32 + arm_ang, amber, 8)
        canvas.drawRoundRect(skia.Rect(rx - 142, ry - 34 + arm_ang, rx - 114, ry - 12 + arm_ang), 5, 5, skia.Paint(Color=green, AntiAlias=True))

    elif action in ("shocked_user", "stumble"):
        _draw_stickman(canvas, W / 2 - 40, floor_y, tl, pose="shocked", accent=red, scale=1.05)
        # Radiating shock sparks
        for k in range(3):
            p = (tl * 1.8 + k * 0.33) % 1.0
            rad = 20 + p * 55
            alpha = int(220 * (1.0 - p))
            canvas.drawCircle(W / 2 + 75, 345, rad, skia.Paint(Color=skia.ColorSetARGB(alpha, 255, 77, 90), Style=skia.Paint.kStroke_Style, StrokeWidth=3.5, AntiAlias=True))
        draw_ar_text(canvas, "!", W / 2 + 75, 360, 56, "#FFD166", tf_bold, hb_bold, stroke_w=4, max_w=80)

    elif action == "phone_scroll":
        _draw_stickman(canvas, 255, floor_y, tl, pose="phone", accent=cyan, scale=1.0)
        # Floating holographic message cards
        for j in range(3):
            dy = ((tl * 45 + j * 48) % 140)
            al = int(230 * (1.0 - dy / 145.0))
            bx = 420 + (j % 2) * 35
            by = 445 - dy
            canvas.drawRoundRect(skia.Rect(bx, by, bx + 165, by + 44), 12, 12, skia.Paint(Color=skia.ColorSetARGB(al, 20, 32, 54), AntiAlias=True))
            canvas.drawRoundRect(skia.Rect(bx, by, bx + 165, by + 44), 12, 12, skia.Paint(Color=skia.ColorSetARGB(al, 0, 229, 255), Style=skia.Paint.kStroke_Style, StrokeWidth=2.5, AntiAlias=True))

    elif action == "money_price":
        _draw_stickman(canvas, 230, floor_y, tl, pose="shocked", accent=amber, scale=0.98)
        # Floating glowing coin & price badge
        bob = math.sin(tl * 4.0) * 10
        canvas.drawCircle(485, 420 + bob, 62, skia.Paint(Color=skia.ColorSetARGB(220, 38, 28, 14), AntiAlias=True))
        canvas.drawCircle(485, 420 + bob, 62, skia.Paint(Color=amber, Style=skia.Paint.kStroke_Style, StrokeWidth=5, AntiAlias=True))
        draw_ar_text(canvas, "$$$", 485, 438 + bob, 48, "#FFD166", tf_bold, hb_bold, stroke_w=0, max_w=110)

    elif action == "car_drive":
        _draw_stickman(canvas, 175, floor_y, tl, pose="explain", accent=cyan, scale=0.92)
        cx_car = 460 + math.sin(tl * 2.5) * 28
        # Sleek vector car body
        canvas.drawRoundRect(skia.Rect(cx_car - 135, floor_y - 82, cx_car + 135, floor_y - 24), 22, 22, skia.Paint(Color=skia.ColorSetARGB(235, 18, 30, 50), AntiAlias=True))
        canvas.drawRoundRect(skia.Rect(cx_car - 135, floor_y - 82, cx_car + 135, floor_y - 24), 22, 22, skia.Paint(Color=cyan, Style=skia.Paint.kStroke_Style, StrokeWidth=4, AntiAlias=True))
        canvas.drawRoundRect(skia.Rect(cx_car - 85, floor_y - 122, cx_car + 65, floor_y - 78), 18, 18, skia.Paint(Color=skia.ColorSetARGB(235, 24, 40, 66), AntiAlias=True))
        canvas.drawRoundRect(skia.Rect(cx_car - 85, floor_y - 122, cx_car + 65, floor_y - 78), 18, 18, skia.Paint(Color=cyan, Style=skia.Paint.kStroke_Style, StrokeWidth=3, AntiAlias=True))
        canvas.drawCircle(cx_car - 78, floor_y - 22, 22, skia.Paint(Color=amber, AntiAlias=True))
        canvas.drawCircle(cx_car + 78, floor_y - 22, 22, skia.Paint(Color=amber, AntiAlias=True))

    elif action == "security_lock":
        _draw_stickman(canvas, 225, floor_y, tl, pose="explain", accent=green, scale=0.95)
        pulse = 1.0 + 0.06 * math.sin(tl * 5.0)
        canvas.save()
        canvas.translate(480, 445)
        canvas.scale(pulse, pulse)
        canvas.drawRoundRect(skia.Rect(-68, -44, 68, 56), 18, 18, skia.Paint(Color=skia.ColorSetARGB(230, 14, 34, 32), AntiAlias=True))
        canvas.drawRoundRect(skia.Rect(-68, -44, 68, 56), 18, 18, skia.Paint(Color=green, Style=skia.Paint.kStroke_Style, StrokeWidth=4.5, AntiAlias=True))
        sh_arc = skia.Path()
        sh_arc.addArc(skia.Rect(-38, -88, 38, -10), 180, 180)
        canvas.drawPath(sh_arc, skia.Paint(Color=green, Style=skia.Paint.kStroke_Style, StrokeWidth=9, AntiAlias=True))
        canvas.restore()

    elif action == "calendar_clock":
        _draw_stickman(canvas, 215, floor_y, tl, pose="explain", accent=cyan, scale=0.95)
        bob = math.sin(tl * 3.6) * 7
        # Animated clock & calendar icon
        cx_k, cy_k = 490, 445 + bob
        canvas.drawCircle(cx_k, cy_k, 68, skia.Paint(Color=skia.ColorSetARGB(230, 18, 28, 48), AntiAlias=True))
        canvas.drawCircle(cx_k, cy_k, 68, skia.Paint(Color=amber, Style=skia.Paint.kStroke_Style, StrokeWidth=4.5, AntiAlias=True))
        ang_m = tl * 3.5
        _line(canvas, cx_k, cy_k, cx_k + math.cos(ang_m) * 44, cy_k + math.sin(ang_m) * 44, cyan, 5)
        _line(canvas, cx_k, cy_k, cx_k, cy_k - 30, amber, 6)

    else:
        # explain_point: Stickman + holographic board with animated bars
        _draw_stickman(canvas, 200, floor_y, tl, pose="explain", accent=cyan, scale=0.95)
        board = skia.Rect(335, 320, 645, 535)
        canvas.drawRoundRect(board, 18, 18, skia.Paint(Color=skia.ColorSetARGB(230, 14, 24, 42), AntiAlias=True))
        canvas.drawRoundRect(board, 18, 18, skia.Paint(Color=cyan, Style=skia.Paint.kStroke_Style, StrokeWidth=3.5, AntiAlias=True))
        for bi, h_max in enumerate([75, 115, 145]):
            bp = min(1.0, max(0.1, (tl - bi * 0.14) / 0.35))
            bx = 395 + bi * 75
            bh = h_max * bp
            canvas.drawRoundRect(skia.Rect(bx, 505 - bh, bx + 38, 505), 8, 8, skia.Paint(Color=amber if bi == 2 else cyan, AntiAlias=True))

    # Crisp Arabic caption pill right below floor
    fact = sc_obj.get("card_fact", "")
    if fact:
        canvas.drawRoundRect(skia.Rect(90, floor_y + 18, W - 90, floor_y + 72), 16, 16, skia.Paint(Color=skia.ColorSetARGB(200, 12, 18, 30), AntiAlias=True))
        draw_ar_text(canvas, fact, W / 2, floor_y + 53, 24, "#F8FAFC", tf_sub, hb_sub, stroke_w=0, max_w=500)
