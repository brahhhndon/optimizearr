"""Every confirm page is sent as HTML: a confirm sent as text/plain shows its markup instead of its buttons (the
Discard staged changes bug). Reads service.py's source. Offline. Run: python3 -m unittest discover -s tests -v"""
import ast, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
SRC = os.path.join(os.path.dirname(HERE), "service.py")


def _name(fn):
    return fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else ""


class ConfirmPagesAreHtml(unittest.TestCase):
    def test_every_render_confirm_send_is_text_html(self):
        with open(SRC) as fh:
            tree = ast.parse(fh.read())
        sends = []
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and _name(node.func) == "_send" and len(node.args) >= 2):
                continue
            body = node.args[1]
            if isinstance(body, ast.Call) and (_name(body.func) == "render_confirm" or
                                               _name(body.func).endswith("_confirm")):
                sends.append(node)
                ctype = node.args[2] if len(node.args) >= 3 else None
                self.assertTrue(isinstance(ctype, ast.Constant) and str(ctype.value).startswith("text/html"),
                                f"service.py:{node.lineno} sends a confirm page without text/html")
        self.assertGreater(len(sends), 10)          # the check found the confirm pages


if __name__ == "__main__":
    unittest.main()
