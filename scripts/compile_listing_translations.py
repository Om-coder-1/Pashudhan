"""Compile the maintained local listing translations without GNU gettext."""
from pathlib import Path
import polib

root = Path(__file__).resolve().parents[1]
rows = [[part.strip() for part in line.split("|")] for line in (root / "scripts/listing_translations.tsv").read_text(encoding="utf-8").splitlines() if line.strip()]
for index, language in enumerate(("hi", "mr"), 1):
    for domain in ("django", "djangojs"):
        path = root / "locale" / language / "LC_MESSAGES" / (domain + ".po")
        catalog = polib.pofile(str(path))
        for row in rows:
            entry = catalog.find(row[0])
            if entry is None:
                entry = polib.POEntry(msgid=row[0])
                catalog.append(entry)
            entry.msgstr = row[index]
            entry.flags = [flag for flag in entry.flags if flag != "fuzzy"]
        catalog.save()
        catalog.save_as_mofile(str(path.with_suffix(".mo")))
