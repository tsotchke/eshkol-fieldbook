"""Build the public index without sending studies to a server."""
from pathlib import Path
import argparse
from html import escape
import re
import workshop

HERE = Path(__file__).resolve().parent
LABELS = {"cart": "Motion", "cooling": "Temperature", "meter": "Instruments",
          "monitor": "Serial capture", "revise": "Amendment", "spring": "Deflection"}


def build(folder, target, live=False):
    base = "../workshop" if live else "Workshop.html"
    source = "" if live else "library/"
    cards = []
    for file in sorted(folder.glob("*.json")):
        item = workshop.load(file)
        key = file.stem
        if not re.fullmatch(r"[a-z0-9-]+", key):
            raise ValueError("use lowercase names with optional digits or hyphens")
        cards.append(f"""<article>
<small>{escape(LABELS.get(key,'Study'))} · {len(item['editions'])} {"edition" if len(item['editions'])==1 else "editions"} · {len(item['rows'])} readings</small>
<h2><a href="{base}#{key}">{escape(item['title'])}</a></h2>
<p>{escape(item['editions'][-1]['reason'])}</p>
<div><a href="{base}#{key}">Run and edit →</a>
<a href="{source}{key}.json" download>Save JSON</a></div>
</article>""")
    if not cards:
        raise ValueError("no studies selected")
    labels = "Synthetic experiments · portable JSON · offline lessons"
    stock = "../stock" if live else "Stock.html"
    compiled = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Eshkol study library</title><style>
*{{box-sizing:border-box}}body{{background:#f6f5ef;color:#123238;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1120px;margin:0 auto;padding:2.5%}}header{{font-weight:700;letter-spacing:-.04em;font-size:21px;border-bottom:1px solid #cbdad5;padding-bottom:16px}}
h1{{font-size:clamp(34px,5vw,58px);line-height:1.07;letter-spacing:-.05em;margin-bottom:8px}}
h2{{font-size:22px;line-height:1.25;margin:12px 0 0;letter-spacing:-.025em}}h2 a{{text-decoration:none;color:#123238}}
p,small{{color:#476368}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px;margin:22px 0}}
article{{display:flex;flex-direction:column;background:white;border-radius:12px;border:1px solid #cbdad5;padding:20px;overflow-wrap:anywhere}}
article div{{margin-top:auto;display:flex;flex-wrap:wrap;gap:15px;justify-content:space-between}}
a{{text-underline-offset:3px;color:#006860;font-weight:600}}a:hover{{text-decoration:underline}}
</style></head><body><main><header>∂ Eshkol · Study library</header>
<h1>What would you measure next?</h1>
<small>{labels}</small>
<p>Pick an experiment. Change an equation, save your reasoning and let someone else test the next reading. Each study opens in Eshkol Workshop.</p>
<section>{''.join(cards)}</section>
<h2>Bring your own question</h2>
<p>Start a <a href="{base}">new study</a>, or try a <a href="{stock}">two-link design</a>. To teach with a study, save an offline lesson. To share the measurements without executable HTML, save the JSON.</p>
<footer><a href="https://github.com/tsotchke/eshkol-fieldbook/blob/motion-linkage/WORKSHOP.md">Guide and contribution instructions</a></footer>
</main></body></html>"""
    target.write_text(compiled, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("library", type=Path)
    cli.add_argument("page", type=Path)
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    build(args.library, args.page, args.live)
