"""Install the optional local segmentation weights with pinned content verification."""
from pathlib import Path
from hashlib import sha256
import sys
import urllib.request
import ssl
import certifi

URL="https://huggingface.co/Xenova/slimsam-77-uniform/resolve/5850ab45f587c112167512ffef949107115e26a0/onnx/"
FILES={"vision_encoder.onnx":"9f8433273a6750b587779baa0cf5508111001bf7e7acfcf585d370139fd366d0",
       "prompt_encoder_mask_decoder.onnx":"f4514391764fbd56e08e119060d874ecd7d52994bfb1968af159e12d4943b5bb"}
HOME=Path(__file__).resolve().parents[1]/"models"/"slimsam"

def fetch(folder):
    folder.mkdir(parents=True,exist_ok=True)
    for name,digest in FILES.items():
        path=folder/name
        if path.exists():
            data=path.read_bytes()
        else:
            ctx=ssl.create_default_context(cafile=certifi.where())
            with urllib.request.urlopen(URL+name,timeout=90,context=ctx) as response:
                data=response.read(25_000_000)
        if sha256(data).hexdigest()!=digest:
            raise ValueError("Unexpected model digest: "+name)
        if not path.exists():
            with path.open("xb") as f:
                f.write(data)
        print(path,len(data),flush=True)

if __name__=="__main__":
    fetch(Path(sys.argv[1]) if len(sys.argv)>1 else HOME)
