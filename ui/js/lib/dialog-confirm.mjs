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

/** @returns {boolean} the server offered the dialog on this page, and the page is a secure context */
function offered() {
  const m = document.querySelector('meta[name="confirm-dialog"]');
  return m?.getAttribute("content") === "on" && window.isSecureContext;
}

/**
 * Open the dialog with an empty frame the press will load. One at a time.
 * @param {string} label what the dialog is for (the pressed button's words)
 * @param {HTMLFormElement} form the pressed form
 */
function openDialog(label, form) {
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
    note.textContent = "Nothing happens until you press the button on the confirm page.";
  });
  dlg.append(bar, frame);
  dlg.addEventListener("close", () => {
    dlg.remove();
    clearBusy(form); // the page stayed: its button works again (quick-forms.mjs marked it busy)
  });
  document.body.append(dlg);
  dlg.showModal();
}

/** @param {SubmitEvent} ev */
function onSubmit(ev) {
  const form = ev.target;
  if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-dialog") || ev.defaultPrevented || !offered()) {
    return;
  }
  const by = ev.submitter;
  if (by?.hasAttribute("formtarget") || form.hasAttribute("target")) {
    return; // a form that already says where it opens: left alone
  }
  openDialog((by?.textContent ?? "").trim().slice(0, 120), form);
  // this press only: the browser reads the target after the submit event, then it is taken off again
  form.setAttribute("target", FRAME_NAME);
  setTimeout(() => form.removeAttribute("target"), 0);
}

if (typeof document !== "undefined") {
  document.addEventListener("submit", onSubmit);
}
