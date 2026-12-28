**Buttons and confirms**

- **A stop of the container waits up to 60 seconds for a button's work** instead of cutting it off. If that isn't
  enough, Status names the button and the title for 3 days, so you can look before you press again.
- **A tip for Unraid, not needed:** Settings → Docker → Docker Stop Timeout at 70 gives a button that time with Unraid's own
  Stop and Update too. They use that number (10 seconds unless you changed it), not the template's. The field may only
  show while Docker is stopped.
- **22 more buttons that can take minutes show a Working… page,** such as Remove from queue, the indexer tests and the
  torrent buttons. Pressed again while it runs, a button opens that page and sends nothing.
- **A double click on a confirm shows the result** of the first click, no longer "wait 30 seconds".
- **A result that came after you left is said.** Search now's message stays until the result is in, and any page you
  open next names what is done and what ended with an error, with a link.
- **A button waits as long as the app may need:** up to 200 seconds, not 90. When its time is over it says what went
  through and what was not sent.

**Pages**

- **A page says when Optimizearr stops answering,** and since when, with a Try again button. A button that gets no answer
  within 30 seconds says that it may still have been done.

**Alerts and jobs**

- **A check that only reads ends at once when the container stops,** so it no longer alerts about apps that stop
  at the same time. It keeps its last result and runs again after the start.
