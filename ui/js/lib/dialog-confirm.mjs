// @ts-check
// The confirm dialog (1.1.0 PR 7, decision 3; service.confirm_dialog, off until checked in Chrome, Firefox and Safari).
//
// Offered only where the server put <meta name=confirm-dialog content=on> in the page (the setting is on and the
// browser sent Fetch Metadata) and the page is a secure context (HTTPS or localhost). An /act button the server
// marked data-dialog opens its confirm in a <dialog>: the person's own press posts the button's own form into a
// same-origin <iframe> there (this script only names the frame as the form's target for that one press). The confirm
// page in the frame is the server's, built and checked as always, and loads no script; its forms and links open in the
// whole tab (target=_top), so pressing its button is a real top-level navigation, which the server's "a person
// pressed this" gate checks. This script never reads, parses or writes the confirm's HTML, and never submits a form.

import { clearBusy } from "./dialog-toast.mjs";

const FRAME_NAME = "oa-confirm";

/**
 * Whether the dialog may open: the server's meta tag says "on" and the page is a secure context.
 * @param {string | null | undefined} meta the content of <meta name=confirm-dialog>, null when the page has none
 * @param {boolean} secure window.isSecureContext
 * @returns {boolean}
 */
export function dialogOffered(meta, secure) {
  return meta === "on" && secure === true;
}

/**
 * 1.1.2 (R16-1): whether a move of the top page is the confirm's own "Cancel, back to <page>": its link opens the
 * page the dialog was opened from (target=_top), so the tab only scrolls to a fragment of the same page (a hashchange)
 * and the dialog would stay open. The same address but its fragment: the dialog closes.
 * @param {string} before the address when the dialog opened
 * @param {string} after the address now
 * @returns {boolean}
 */
export function backToOpener(before, after) {
  const cut = (/** @type {string} */ u) => String(u || "").split("#")[0];
  return Boolean(before) && cut(before) === cut(after);
}

/** @returns {boolean} the server offered the dialog on this page, and the page is a secure context */
function offered() {
  const m = document.querySelector('meta[name="confirm-dialog"]');
  return dialogOffered(m?.getAttribute("content"), window.isSecureContext);
}

/**
 * Open the dialog with an empty frame the press will load. One at a time.
 * @param {string} label what the dialog is for (the pressed button's words)
 * @param {HTMLFormElement} form the pressed form
 * @param {HTMLElement | null} by the pressed button: focus goes back to it when the dialog closes
 */
function openDialog(label, form, by) {
  document.getElementById("oa-confirm-dlg")?.remove();
  const dlg = document.createElement("dialog");
  dlg.id = "oa-confirm-dlg";
  dlg.className = "cdlg";
  dlg.setAttribute("aria-label", label ? `Confirm: ${label}` : "Confirm");
  const bar = document.createElement("div");
  bar.className = "cdlg-bar";
  const note = document.createElement("p");
  note.className = "mut";
  note.setAttribute("aria-live", "polite");
  note.textContent = "Opening the confirm page…";
  const close = document.createElement("button");
  close.type = "button";
  close.className = "small";
  close.textContent = "Close ✕";
  close.addEventListener("click", () => dlg.close());
  bar.append(note, close);
  const frame = document.createElement("iframe");
  frame.name = FRAME_NAME;
  frame.title = "Confirm page";
  frame.addEventListener("load", () => {
    // true of a confirm page and of the server's "Not done" page alike (the login has ended, Report only, a
    // refusal): this script never reads which one the frame holds
    note.textContent = "Nothing is done unless you press a button on the page below.";
  });
  dlg.append(bar, frame);
  // the confirm's Cancel lands on this same page (its back link plus a #row fragment): that move closes the dialog.
  // Listened to only while the dialog is open
  const opened = window.location.href;
  const onMove = () => {
    if (backToOpener(opened, window.location.href)) {
      dlg.close();
    }
  };
  window.addEventListener("hashchange", onMove);
  window.addEventListener("popstate", onMove);
  dlg.addEventListener("close", () => {
    window.removeEventListener("hashchange", onMove);
    window.removeEventListener("popstate", onMove);
    dlg.remove();
    clearBusy(form); // the page stayed: its button works again (quick-forms.mjs marked it busy)
    // the browser puts focus back on the button before clearBusy, while it is still disabled, so it lands on the
    // page itself: put it back on the button now that it works again
    if (by?.isConnected) {
      by.focus();
    }
  });
  document.body.append(dlg);
  dlg.showModal();
}

/** @param {SubmitEvent} ev */
export function onSubmit(ev) {
  const form = ev.target;
  if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-dialog") || ev.defaultPrevented || !offered()) {
    return;
  }
  const by = ev.submitter;
  if (by?.hasAttribute("formtarget") || form.hasAttribute("target")) {
    return; // a form that already says where it opens: left alone
  }
  openDialog((by?.textContent ?? "").trim().slice(0, 120), form, by ?? null);
  // this press only: the browser reads the target after the submit event, then it is taken off again
  form.setAttribute("target", FRAME_NAME);
  setTimeout(() => form.removeAttribute("target"), 0);
}

if (typeof document !== "undefined") {
  document.addEventListener("submit", onSubmit);
}
