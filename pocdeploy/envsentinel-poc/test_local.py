"""Run the inline Lambda code locally against the sample files - no AWS needed.
Usage: python3 test_local.py
"""
import io, sys, types, pathlib, yaml

HERE = pathlib.Path(__file__).parent

# CloudFormation tags like !Ref / !GetAtt: just let them load as plain values.
class Loader(yaml.SafeLoader):
    pass
Loader.add_multi_constructor("!", lambda l, s, n: None)

tpl = yaml.load((HERE / "template.yaml").read_text(), Loader=Loader)
code = tpl["Resources"]["ScannerFunction"]["Properties"]["Code"]["ZipFile"]
print(f"inline code size: {len(code)} / 4096 chars")
assert len(code) <= 4096, "inline Lambda code too big for ZipFile"

# Fake boto3 so the module imports without credentials.
class FakeS3:
    class exceptions:
        class NoSuchKey(Exception):
            pass
    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO((HERE / "samples" / Key).read_bytes())}
sys.modules["boto3"] = types.SimpleNamespace(client=lambda _: FakeS3())

mod = types.ModuleType("index")
exec(code, mod.__dict__)

def event(key, size=100):
    return {"detail": {"bucket": {"name": "demo-bucket"}, "object": {"key": key, "size": size}}}

leaky = mod.handler(event("leaky.env"), None)
clean = mod.handler(event("clean.env"), None)
big = mod.handler(event("leaky.env", size=5_000_000), None)

assert len(leaky["findings"]) >= 4, leaky
assert clean["findings"] == [], clean
assert big["status"] == "skipped"
assert all("EXAMPLE" not in f["match"] for f in leaky["findings"]), "secrets must be masked"
print("\nALL CHECKS PASSED")
