"""OCR screenshots and save to text file"""
import sys, os, json

sys.path.insert(0, r'D:\workspace\Umi-OCR-main\Umi-OCR_Rapid_v2.1.5\UmiOCR-data\plugins\win7_x64_RapidOCR-json')
from rapidocr import Rapid_pipe

exe_path = r'D:\workspace\Umi-OCR-main\Umi-OCR_Rapid_v2.1.5\UmiOCR-data\plugins\win7_x64_RapidOCR-json\RapidOCR-json.exe'

cfg = {
    "models": "models",
    "det": "ch_PP-OCRv3_det_infer.onnx",
    "cls": "ch_ppocr_mobile_v2.0_cls_infer.onnx",
    "rec": "rec_ch_PP-OCRv4_infer.onnx",
    "keys": "dict_chinese.txt",
    "ensureAscii": 0,
    "numThread": 4,
    "doAngle": 1,
    "mostAngle": 1,
    "maxSideLen": 1024,
}

pipe = Rapid_pipe(exe_path, cfg)

img_dir = r'D:\Sysdate\Pictures\AI素材\qwenpaw'
output = []

images = sorted([f for f in os.listdir(img_dir) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp'))])
print(f"Found {len(images)} images")

for img_name in images:
    img_path = os.path.join(img_dir, img_name)
    output.append(f'\n===== {img_name} =====')
    print(f'Processing {img_name}...')
    try:
        res = pipe.run(img_path)
        if res.get('code') == 100:
            items = []
            for item in res['data']:
                text = item.get('text', '')
                if text.strip():
                    items.append(text)
            output.extend(items)
        elif res.get('code') == 101:
            output.append('(No text)')
        else:
            output.append(f'[code={res.get("code")}]: {str(res.get("data",""))[:200]}')
    except Exception as e:
        output.append(f'[Error] {e}')

pipe.exit()

out_path = r'D:\workspace\_memory_\plans\_ocr_results.txt'
with open(out_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(output))

print(f'\nDone! {len(output)} lines written to {out_path}')
