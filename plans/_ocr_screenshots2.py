"""OCR screenshots using RapidOCR pipe mode"""
import sys, os, json, base64

# Add plugin path
sys.path.insert(0, r'D:\workspace\Umi-OCR-main\Umi-OCR_Rapid_v2.1.5\UmiOCR-data\plugins\win7_x64_RapidOCR-json')

from rapidocr import Rapid_pipe

exe_path = r'D:\workspace\Umi-OCR-main\Umi-OCR_Rapid_v2.1.5\UmiOCR-data\plugins\win7_x64_RapidOCR-json\RapidOCR-json.exe'

# Start with chinese config
cfg = {
    "models": "models",
    "det": "ch_PP-OCRv3_det_infer.onnx",
    "cls": "ch_ppocr_mobile_v2.0_cls_infer.onnx",
    "rec": "rec_ch_PP-OCRv4_infer.onnx",
    "keys": "dict_chinese.txt",
    "ensureAscii": 1,
    "numThread": 4,
    "doAngle": 1,
    "mostAngle": 1,
    "maxSideLen": 1024,
}

pipe = Rapid_pipe(exe_path, cfg)

img_dir = r'D:\Sysdate\Pictures\AI素材\qwenpaw'
images = [f for f in sorted(os.listdir(img_dir)) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp'))]

for img_name in images:
    img_path = os.path.join(img_dir, img_name)
    print(f'===== {img_name} =====')
    try:
        res = pipe.run(img_path)
        if res.get('code') == 100:
            for item in res['data']:
                text = item.get('text', '')
                if text.strip():
                    print(text)
        elif res.get('code') == 101:
            print('(No text)')
        else:
            print(f'[code={res.get("code")}]: {str(res.get("data",""))[:200]}')
    except Exception as e:
        print(f'[Error] {e}')

pipe.exit()
