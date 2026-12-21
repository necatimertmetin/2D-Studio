"""Gallery relationships recorded in output metadata and job folders."""
from core.compatibility import legacy_parameters
import json

from core.state import CIKTI, ISLER, read_output_metadata
from media import references


def related_assets():
    from media.gallery import gallery_items
    from server.audio_gallery import audio_items

    dugumler, kimlikler, kenarlar = {}, {}, set()
    for o in gallery_items():
        if o.get("referans_id"):
            key = "ref/" + o["referans_id"]
            kimlikler[o["referans_id"]] = key
        elif o.get("is_"):
            key = "is/" + o["is_"]
        elif o.get("yol"):
            key = "cikti/" + o["yol"]
            if o.get("kutuphane_id"):
                kimlikler[o["kutuphane_id"]] = key
        else:
            continue
        dugumler[key] = {"key": key, "item": o}

    for ses in audio_items():
        key = "cikti/" + ses["path"]
        dugumler[key] = {"key": key, "audio": ses["path"], "name": ses["name"]}

    @legacy_parameters(kaynak="source", hedef="target")
    def connect_assets(source, target):
        if source in dugumler and target in dugumler and source != target:
            kenarlar.add((source, target))

    for key, dugum in dugumler.items():
        if key.startswith("cikti/"):
            path = CIKTI / key[6:]
            d = read_output_metadata(path) or {}
            if isinstance(d.get("kaynak"), str):
                connect_assets("cikti/" + d["kaynak"], key)
            for ref in d.get("kaynak_refler") or []:
                connect_assets(kimlikler.get(ref), key)
            if d.get("tur") == "duzenle" and not d.get("kaynak_refler"):
                from media.gallery import edit_inputs
                for name in edit_inputs(path):
                    p = references.resolve_reference(name)
                    if p:
                        connect_assets(kimlikler.get(references.find_reference_id(p.read_bytes())), key)
        elif key.startswith("is/"):
            folder = ISLER / key[3:]
            file = folder / "is.json"
            if not file.is_file():
                continue
            d = json.loads(file.read_text(encoding="utf-8"))
            if d.get("devam_is"):
                connect_assets("is/" + d["devam_is"], key)
            # Only match exact file contents to known gallery images.
            for p in [folder / "baslangic.png", *folder.glob("h3_gorsel_*.png")]:
                if p.is_file():
                    connect_assets(kimlikler.get(references.find_reference_id(p.read_bytes())), key)
    return dugumler, kenarlar


def asset_lineage(anahtar):
    dugumler, kenarlar = related_assets()
    return {"sources": [dugumler[k] for k, h in sorted(kenarlar) if h == anahtar],
            "outputs": [dugumler[h] for k, h in sorted(kenarlar) if k == anahtar]}
