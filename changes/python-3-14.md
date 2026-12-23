- **Running from a clone now needs Python 3.14.** An older Python is refused at the start, in one sentence. The
  container brings its own Python: update the image and there is nothing else to do.

**For contributors**

- **Python 3.14 is the floor and the only version CI tests.** The image, ruff and `doctor` use it too.
