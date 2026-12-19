import base64, subprocess, sys, os, json
from playwright.sync_api import sync_playwright
here = os.path.dirname(os.path.abspath(__file__))
data = open(os.path.join(here, "video_data.json")).read()
words = open(os.path.join(here, "audio", "words.json")).read()
html = open(os.path.join(here, "demo.html")).read().replace("__DATA__", data).replace("__WORDS__", words)
open(os.path.join(here, "demo_built.html"), "w").write(html)
FPS = int(sys.argv[1]) if len(sys.argv) > 1 else 30
stills = [float(x) for x in sys.argv[2:]]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 1920, "height": 1080})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("file://" + os.path.join(here, "demo_built.html"))
    pg.wait_for_function("window.ready === true")
    if stills:
        for t in stills:
            d = pg.evaluate(f"window.renderAt({t})")
            open(os.path.join(here, f"still_{t:05.1f}.jpg"), "wb").write(base64.b64decode(d.split(",")[1]))
        print("stills done", errs)
    else:
        end = pg.evaluate("window.END")
        out = os.path.join(here, "video_only.mp4")
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                               "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        n = int(round(end * FPS))
        for i in range(n):
            d = pg.evaluate(f"window.renderAt({i / FPS})")
            ff.stdin.write(base64.b64decode(d.split(",")[1]))
        ff.stdin.close(); ff.wait()
        print("frames", n, "errors", errs)
    b.close()
