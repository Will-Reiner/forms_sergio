"""Diagnóstico de Maturidade — app Flask mínimo.
Rodar: pip install -r requirements.txt && python app.py
"""
import json, sqlite3, math, os
from pathlib import Path
from flask import Flask, render_template, request, jsonify, abort, Response

BASE = Path(__file__).parent
DB_PATH = BASE / "data.db"
CONTENT = json.loads((BASE / "content" / "questions.json").read_text(encoding="utf-8"))

app = Flask(__name__)


# ---------- DB ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS submissions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            company_name TEXT, company_size TEXT, segment TEXT, role TEXT,
            user_name TEXT, user_email TEXT, user_phone TEXT,
            answers_json TEXT,
            score INTEGER, level TEXT,
            per_pillar_json TEXT,
            consent INTEGER DEFAULT 0
        )""")

init_db()


# ---------- Scoring ----------
def compute_result(answers):
    """answers: {question_id: option_id} -> dict com score, level, per_pillar."""
    pillars = CONTENT["pillars"]
    totals = {p: [] for p in pillars}
    for q in CONTENT["questions"]:
        opt_id = answers.get(q["id"])
        if not opt_id:
            continue
        opt = next((o for o in q["options"] if o["id"] == opt_id), None)
        if opt:
            totals[q["pillar"]].append(opt["weight"])
    per_pillar = {p: (round(sum(v)/len(v)) if v else 0) for p, v in totals.items()}
    score = round(sum(per_pillar.values()) / len(pillars)) if pillars else 0
    level = next((lv for lv in CONTENT["levels"] if lv["min"] <= score <= lv["max"]),
                 CONTENT["levels"][0])
    return {"score": score, "level": level, "per_pillar": per_pillar}


# ---------- Radar SVG ----------
def radar_svg(per_pillar, size=280):
    labels = list(per_pillar.keys())
    values = list(per_pillar.values())
    n = len(labels)
    cx = cy = size/2
    radius = size*0.36
    def pt(i, v):
        ang = -math.pi/2 + 2*math.pi*i/n
        r = radius * (v/100)
        return (cx + r*math.cos(ang), cy + r*math.sin(ang))
    def grid_pt(i, frac):
        ang = -math.pi/2 + 2*math.pi*i/n
        r = radius*frac
        return (cx + r*math.cos(ang), cy + r*math.sin(ang))

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">']
    # grade
    for frac in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join(f"{x:.1f},{y:.1f}" for i in range(n) for x,y in [grid_pt(i,frac)])
        svg.append(f'<polygon points="{pts}" fill="none" stroke="rgba(247,238,235,0.15)" stroke-width="0.8"/>')
    # eixos
    for i in range(n):
        x,y = grid_pt(i, 1.0)
        svg.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="rgba(247,238,235,0.12)"/>')
    # polígono dos valores
    pts = " ".join(f"{x:.1f},{y:.1f}" for i,v in enumerate(values) for x,y in [pt(i,v)])
    svg.append(f'<polygon points="{pts}" fill="rgba(230,78,16,0.35)" stroke="#E64E10" stroke-width="1.5"/>')
    # labels + %
    for i,(lab,v) in enumerate(zip(labels, values)):
        lx, ly = grid_pt(i, 1.22)
        anchor = "middle"
        if lx < cx-5: anchor="end"
        elif lx > cx+5: anchor="start"
        svg.append(f'<text x="{lx:.1f}" y="{ly:.1f}" fill="#F7EEEB" font-size="8" text-anchor="{anchor}">{lab}</text>')
        svg.append(f'<text x="{lx:.1f}" y="{ly+9:.1f}" fill="#E64E10" font-size="9" font-weight="700" text-anchor="{anchor}">{v}%</text>')
    svg.append("</svg>")
    return "".join(svg)


# ---------- Rotas ----------
@app.get("/")
def index():
    return render_template("index.html", data=CONTENT, data_json=json.dumps(CONTENT))

@app.post("/api/submit")
def api_submit():
    body = request.get_json(force=True)
    company = body.get("company", {})
    personal = body.get("personal", {})
    answers = body.get("answers", {})
    res = compute_result(answers)
    with db() as c:
        cur = c.execute("""INSERT INTO submissions
            (company_name, company_size, segment, role,
             user_name, user_email, user_phone,
             answers_json, score, level, per_pillar_json, consent)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (company.get("company_name"), company.get("company_size"),
             company.get("segment"), company.get("role"),
             personal.get("user_name"), personal.get("user_email"), personal.get("user_phone"),
             json.dumps(answers, ensure_ascii=False),
             res["score"], res["level"]["name"],
             json.dumps(res["per_pillar"], ensure_ascii=False),
             1 if body.get("consent") else 0))
        sub_id = cur.lastrowid
    return jsonify({
        "id": sub_id,
        "score": res["score"],
        "level": res["level"]["name"],
        "summary": res["level"]["summary"],
        "per_pillar": res["per_pillar"],
    })

@app.get("/report/<int:sub_id>.pdf")
def report_pdf(sub_id):
    with db() as c:
        row = c.execute("SELECT * FROM submissions WHERE id=?", (sub_id,)).fetchone()
    if not row:
        abort(404)
    per_pillar = json.loads(row["per_pillar_json"])
    answers = json.loads(row["answers_json"])
    score = row["score"]
    level = next((lv for lv in CONTENT["levels"] if lv["name"] == row["level"]),
                 CONTENT["levels"][0])
    current_level_idx = next((i for i,lv in enumerate(CONTENT["levels"]) if lv["name"] == row["level"]), 0)

    # feedbacks por pilar
    feedback_by_pillar = {p: [] for p in CONTENT["pillars"]}
    for q in CONTENT["questions"]:
        opt_id = answers.get(q["id"])
        if not opt_id: continue
        opt = next((o for o in q["options"] if o["id"] == opt_id), None)
        if opt and opt.get("feedback"):
            feedback_by_pillar[q["pillar"]].append(opt["feedback"])

    html = render_template("report_pdf.html",
        sub=row, score=score, level=level,
        pillars=CONTENT["pillars"],
        pillar_descriptions=CONTENT["pillar_descriptions"],
        per_pillar=per_pillar,
        feedback_by_pillar=feedback_by_pillar,
        levels=CONTENT["levels"],
        current_level_idx=current_level_idx,
        radar_svg=radar_svg(per_pillar),
        pdf_css=(BASE/"static"/"css"/"pdf.css").as_uri(),
    )

    try:
        from weasyprint import HTML
        pdf_bytes = HTML(string=html, base_url=str(BASE)).write_pdf()
        return Response(pdf_bytes, mimetype="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="diagnostico_{sub_id}.pdf"'})
    except Exception as e:
        # Fallback: retorna o HTML para debug se WeasyPrint não estiver instalado
        return Response(
            f"<!-- WeasyPrint falhou: {e} -->\n" + html,
            mimetype="text/html"
        )

@app.post("/api/resend/<int:sub_id>")
def api_resend(sub_id):
    # TODO: integrar SMTP real. Por enquanto só confirma.
    with db() as c:
        row = c.execute("SELECT user_email FROM submissions WHERE id=?", (sub_id,)).fetchone()
    if not row: abort(404)
    return jsonify({"ok": True, "email": row["user_email"]})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
