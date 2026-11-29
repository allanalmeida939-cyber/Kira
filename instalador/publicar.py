"""Publica a Kira no GitHub (allanalmeida939-cyber/Kira).

Uso (rodar com o Python da Kira V8: agent\\venv\\Scripts\\python.exe):
  publicar.py primeira                 -> monta o instalador, cria a release "instalador" e grava o estado base
  publicar.py atualizar --notas "..."  -> versão +1, pacote só com o que mudou (release vX.Y.Z) e código no repositório
  publicar.py codigo                   -> só sobe o código-fonte para o repositório (sem release)

Antes de "atualizar", as mudanças da Kira V8 do Alan já têm que estar trazidas para a cópia (app/) SEM dados pessoais.
O estado do que foi publicado fica em instalador/estado/manifesto.json (hash de cada arquivo da cópia).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                      # Desktop\Kira Instalador
APP = ROOT / "app"
SAIDA = ROOT / "saida"
ESTADO = HERE / "estado"
MANIFEST = ESTADO / "manifesto.json"
REPO = "allanalmeida939-cyber/Kira"
REPO_DIR = Path(r"C:\Users\User\Desktop\Kira-GitHub")
ISCC = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Inno Setup 6" / "ISCC.exe"
API = f"https://api.github.com/repos/{REPO}"
COMPLETA_MB = 300  # pacote maior que isso = manda reinstalar com o instalador completo

sys.path.insert(0, str(APP / "scripts"))
from kira_dados import DATA_DIRS  # noqa: E402

SKIP_PARTS = {"__pycache__", "launcher"}
SKIP_PREFIX = [d.replace("\\", "/") + "/" for d in DATA_DIRS] + ["agent/tests/", "tests/", "wpf/KiraWpf/bin/", "wpf/KiraWpf/obj/"]

# o que NÃO vai para o repositório (programas grandes: vão só dentro do instalador)
GIT_SKIP_PREFIX = SKIP_PREFIX + ["python/", "node/", "bin/", "models/", "livekit/", "wpf/publish/", "whatsapp_bridge/node_modules/"]
GIT_SKIP_NAME = re.compile(r"(^Kira\.exe$|^local\.properties$|\.jks$|\.apk$|\.pyc$|^test_.*\.py$|\.sqlite3.*$|\.db$|\.log$)")


def rel(p: Path) -> str:
    return p.relative_to(APP).as_posix()


def wanted(r: str) -> bool:
    parts = r.split("/")
    if SKIP_PARTS & set(parts) or r.endswith(".pyc") or parts[-1].startswith("test_") and r.startswith("scripts/"):
        return False
    return not any(r.startswith(s) for s in SKIP_PREFIX)


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def manifest() -> dict[str, str]:
    out = {}
    for p in APP.rglob("*"):
        if p.is_file() and not p.is_symlink():
            r = rel(p)
            if wanted(r):
                out[r] = sha(p)
    return out


def token() -> str:
    r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, check=True)
    m = re.search(r"^password=(.+)$", r.stdout, re.M)
    if not m:
        sys.exit("Sem login do GitHub neste PC (git credential).")
    return m.group(1).strip()


def gh() -> httpx.Client:
    return httpx.Client(headers={"Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json", "User-Agent": "Kira-publicar"}, timeout=60.0)


def upload(c: httpx.Client, release: dict, path: Path, name: str | None = None) -> None:
    name = name or path.name
    for a in release.get("assets") or []:
        if a["name"] == name.replace(" ", "."):
            c.delete(f"{API}/releases/assets/{a['id']}").raise_for_status()
    url = release["upload_url"].split("{")[0]
    size = path.stat().st_size
    print(f"  enviando {name} ({size // (1 << 20)} MB)...", flush=True)

    def chunks():
        with path.open("rb") as f:
            while b := f.read(8 << 20):
                yield b

    r = c.post(url, params={"name": name}, content=chunks(), headers={"Content-Type": "application/octet-stream", "Content-Length": str(size)}, timeout=httpx.Timeout(60.0, write=None, read=600.0))
    r.raise_for_status()


def get_or_create_release(c: httpx.Client, tag: str, title: str, body: str) -> dict:
    r = c.get(f"{API}/releases/tags/{tag}")
    if r.status_code == 200:
        rel_ = r.json()
        return c.patch(f"{API}/releases/{rel_['id']}", json={"name": title, "body": body}).raise_for_status().json()
    return c.post(f"{API}/releases", json={"tag_name": tag, "target_commitish": "main", "name": title, "body": body, "make_latest": "true" if tag == "instalador" else "false"}).raise_for_status().json()


def build_wpf_if_changed() -> None:
    exe = APP / "wpf" / "publish" / "KiraWpf.exe"
    src = [p for p in (APP / "wpf" / "KiraWpf").rglob("*") if p.suffix in (".cs", ".xaml", ".csproj") and "\\bin\\" not in str(p) and "\\obj\\" not in str(p)]
    if exe.exists() and all(p.stat().st_mtime <= exe.stat().st_mtime for p in src):
        return
    print("WPF mudou: publicando de novo...", flush=True)
    subprocess.run(["dotnet", "publish", "-c", "Release", "-r", "win-x64", "--self-contained", "true", "-o", "..\\publish", "-nologo", "-v", "q"], cwd=APP / "wpf" / "KiraWpf", check=True)


def build_installer() -> list[Path]:
    print("Montando o instalador...", flush=True)
    for old in SAIDA.glob("Instalar Kira*"):
        old.unlink()
    subprocess.run([str(ISCC), "/Q", str(HERE / "Kira.iss")], check=True)
    return sorted(SAIDA.glob("Instalar Kira*"))


def publish_installer(c: httpx.Client, version: str, notes: str) -> None:
    files = build_installer()
    body = (f"**Kira {version}** — instalador completo.\n\nBaixe os **dois** arquivos abaixo (`Instalar.Kira.exe` e `Instalar.Kira-1.bin`), "
            "deixe os dois na mesma pasta e abra o `Instalar.Kira.exe`.\n\n"
            "Se aparecer \"O Windows protegeu o computador\", clique em **Mais informações → Executar assim mesmo**.\n\n" + notes)
    rel_ = get_or_create_release(c, "instalador", f"Instalador da Kira {version}", body)
    for a in rel_.get("assets") or []:  # tira o instalador antigo
        c.delete(f"{API}/releases/assets/{a['id']}").raise_for_status()
    rel_["assets"] = []
    for f in files:
        upload(c, rel_, f)


def sync_code(msg: str) -> None:
    """Copia o código-fonte da cópia (sem programas grandes, testes e dados) para o repositório e dá push."""
    if not (REPO_DIR / ".git").exists():
        sys.exit(f"Repositório local não encontrado: {REPO_DIR}")
    subprocess.run(["git", "pull", "--ff-only"], cwd=REPO_DIR, check=True)
    keep = {".git"}
    for p in REPO_DIR.iterdir():
        if p.name not in keep:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    n = 0
    for p in APP.rglob("*"):
        if not p.is_file():
            continue
        r = rel(p)
        if not wanted(r) or any(r.startswith(s) for s in GIT_SKIP_PREFIX) or GIT_SKIP_NAME.search(p.name):
            continue
        dst = REPO_DIR / r
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        n += 1
    shutil.copytree(HERE / "repo", REPO_DIR, dirs_exist_ok=True)  # README, .gitignore, docs
    inst = REPO_DIR / "instalador"
    inst.mkdir(exist_ok=True)
    for name in ("Kira.iss", "TERMOS.txt", "publicar.py"):
        shutil.copy2(HERE / name, inst / name)
    (REPO_DIR / "launcher").mkdir(exist_ok=True)
    for f in (APP / "launcher").glob("*"):
        shutil.copy2(f, REPO_DIR / "launcher" / f.name)
    print(f"código: {n} arquivos", flush=True)
    subprocess.run(["git", "add", "-A"], cwd=REPO_DIR, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO_DIR).returncode == 0:
        print("código: nada mudou")
        return
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=REPO_DIR, check=True)
    subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=REPO_DIR, check=True)


def cmd_primeira(_a) -> None:
    version = (APP / "VERSION").read_text().strip()
    build_wpf_if_changed()
    with gh() as c:
        publish_installer(c, version, "Primeira versão pública.")
    ESTADO.mkdir(exist_ok=True)
    MANIFEST.write_text(json.dumps({"versao": version, "arquivos": manifest()}, indent=0), encoding="utf-8")
    sync_code(f"Kira {version}: versão do instalador")
    print(f"PRONTO: instalador {version} publicado")


def cmd_atualizar(a) -> None:
    old = json.loads(MANIFEST.read_text(encoding="utf-8"))
    major, minor, patch = (int(x) for x in old["versao"].split("."))
    version = a.versao or f"{major}.{minor}.{patch + 1}"
    (APP / "VERSION").write_text(version, encoding="ascii")
    build_wpf_if_changed()
    new = manifest()
    changed = sorted(r for r, h in new.items() if old["arquivos"].get(r) != h)
    removed = sorted(r for r in old["arquivos"] if r not in new)
    if changed == ["VERSION"] and not removed:
        (APP / "VERSION").write_text(old["versao"], encoding="ascii")
        sys.exit("Nada mudou na cópia desde a última publicação.")
    ESTADO.mkdir(exist_ok=True)
    z = ESTADO / f"kira-atualizacao-{version}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for r in changed:
            zf.write(APP / r, r)
    big = z.stat().st_size > COMPLETA_MB << 20
    info = {"versao": version, "completa": big, "sha256": sha(z), "remover": removed, "notas": a.notas}
    info_path = ESTADO / "atualizacao.json"
    info_path.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"versão {version}: {len(changed)} arquivos mudaram, {len(removed)} removidos, pacote {z.stat().st_size // 1024} KB{' (COMPLETA)' if big else ''}")
    lista = "\n".join(f"- `{r}`" for r in changed[:40]) + ("\n- ..." if len(changed) > 40 else "")
    with gh() as c:
        rel_ = c.post(f"{API}/releases", json={"tag_name": f"v{version}", "target_commitish": "main", "name": f"Kira {version}",
                                              "body": f"{a.notas}\n\n<details><summary>Arquivos que mudaram ({len(changed)})</summary>\n\n{lista}\n</details>",
                                              "make_latest": "false"}).raise_for_status().json()
        upload(c, rel_, info_path)
        if not big:
            upload(c, rel_, z)
        if big or a.instalador:
            publish_installer(c, version, a.notas)
    MANIFEST.write_text(json.dumps({"versao": version, "arquivos": new}, indent=0), encoding="utf-8")
    z.unlink(missing_ok=True)
    sync_code(f"Kira {version}: {a.notas.splitlines()[0][:70] if a.notas else 'atualização'}")
    print(f"PRONTO: Kira {version} publicada; as Kiras instaladas vão avisar em até 6 horas (ou ao abrir).")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("primeira")
    up = sub.add_parser("atualizar")
    up.add_argument("--notas", required=True)
    up.add_argument("--versao")
    up.add_argument("--instalador", action="store_true", help="também refaz o instalador completo")
    sub.add_parser("codigo")
    a = ap.parse_args()
    if a.cmd == "primeira":
        cmd_primeira(a)
    elif a.cmd == "atualizar":
        cmd_atualizar(a)
    else:
        sync_code("Kira: código atualizado")


if __name__ == "__main__":
    main()
