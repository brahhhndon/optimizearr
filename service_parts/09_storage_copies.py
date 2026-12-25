# ================================================================= Dated copies of the file list (1.2.0)
# The weekly storage check keeps its list of every library file as a dated copy too (arrtool.keep_storage_copy), for the
# day a disk dies: which files were there. This part lists them and hands one out. It only reads: no form, no button,
# and nothing here removes one.
STORAGE_COPY_PATH = "/storage/copy"


def storage_copy_size(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} KB"


def storage_copies_html(copies):
    """the fold that lists them. copies: arrtool.storage_copies(state_dir), newest first; "" when there are none"""
    if not copies:
        return ""
    kept = sum(c["kept"] for c in copies)
    rows = "".join(
        f"<tr><td>{_e(c['at'][:16].replace('T', ' '))}</td><td>{storage_copy_size(c['size'])}</td>"
        f"<td>{'kept for good: files were gone after it' if c['kept'] else ''}</td>"
        f"<td><a href='{_e(page_url(STORAGE_COPY_PATH, name=c['name']))}' download "
        f"aria-label='Download the file list of {_e(c['at'][:16].replace('T', ' '))}'>Download</a></td></tr>"
        for c in copies)
    return ("<details class=hfold id=file-list-copies><summary>Older file lists: "
            + _e(plural(len(copies), "copy", "copies")) + (f", {kept} kept for good" if kept else "")
            + "</summary><p class=mut>Each weekly storage check also keeps its list of every library file here, so "
            f"after a disk dies you can see what was on it. One copy a week stays for {arrtool.STORAGE_COPIES_KEEP} weeks, "
            "and the newest one. When a library has lost "
            f"{arrtool.STORAGE_COPIES_LOSS} files or more, the copy from before is kept for good, up to "
            f"{arrtool.STORAGE_COPIES_KEPT_MAX} of them. To remove one of those, delete the file in "
            f"<code>state/{arrtool.STORAGE_COPIES_DIR}</code>. Download needs the owner's login.</p>"
            "<table><tr><th>made</th><th>size</th><th>note</th><th><span class=sr>Download</span></th></tr>"
            + rows + "</table></details>")


def storage_copy_get(handler, q, role):
    """GET /storage/copy?name=: one copy as a download, for the owner's login only. name: one of the list, never a path"""
    if role == "viewer":
        return handler._send(403, "viewer login: only the owner's login can download a file list\n")
    if role != "admin":
        return handler._need_login()
    name = q.get("name")
    data = arrtool.read_storage_copy(handler.service.state_dir, name) if isinstance(name, str) else None
    if data is None:
        return handler._send(404, "no such copy\n")
    return handler._send(200, data, "application/gzip",
                         extra={"Content-Disposition": f'attachment; filename="optimizearr-{name}"'})
