from pathlib import Path
from datetime import datetime
import zipfile

nav = Path("templates/_navigation.html")
css = Path("static/meu_motion.css")

# Backup both files
backup = Path("create_navigation_backup_" +
              datetime.now().strftime("%Y%m%d_%H%M%S") + ".zip")

with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(nav, arcname="_navigation.html")
    z.write(css, arcname="meu_motion.css")

print("Backup created:", backup)

html = nav.read_text(encoding="utf-8")

start = html.find('    <a href="{{ url_for(\'create\') }}"')
end = html.find('    </a>', start)

if start == -1 or end == -1:
    raise SystemExit("ERROR: Could not locate the Create navigation link.")

end += len("    </a>")

new_link = '''    <a href="{{ url_for('create') }}"
       class="meu-nav-create {% if request.endpoint in ('create', 'create_video') %}is-active{% endif %}"
       aria-label="Create content">
        <svg class="meu-nav-icon" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 4v16M4 12h16"
                  fill="none" stroke="currentColor"
                  stroke-width="3" stroke-linecap="round"/>
        </svg>
        <span>Create</span>
    </a>'''

html = html[:start] + new_link + html[end:]
html = html.replace("meu_motion.css') }}?v=3", "meu_motion.css') }}?v=4")
html = html.replace("meu_motion.js') }}?v=3", "meu_motion.js') }}?v=4")
nav.write_text(html, encoding="utf-8")

styles = '''

/* Highlighted Meu Tube Create navigation */
.meu-app-nav a.meu-nav-create {
    color: #ffffff;
    font-weight: 800;
}

.meu-app-nav a.meu-nav-create .meu-nav-icon {
    width: 28px;
    height: 28px;
    padding: 4px;
    border-radius: 9px;
    background: #ff3030;
    color: #ffffff;
}

.meu-app-nav a.meu-nav-create.is-active {
    color: #ff3030;
}
'''

current_css = css.read_text(encoding="utf-8")

if "Highlighted Meu Tube Create navigation" not in current_css:
    css.write_text(current_css.rstrip() + "\n" + styles, encoding="utf-8")

print("SUCCESS: Create navigation updated.")
print("SUCCESS: CSS styling updated.")
print("SUCCESS: Cache version changed to v4.")
