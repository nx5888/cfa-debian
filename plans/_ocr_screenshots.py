"""Use Umi-OCR RapidOCR to OCR screenshots"""
import sys
import os

# Add Umi-OCR plugin path
plugin_dir = r'D:\workspace\Umi-OCR-main\Umi-OCR_Rapid_v2.1.5\UmiOCR-data\plugins\win7_x64_RapidOCR-json'
sys.path.insert(0, plugin_dir)

from rapidocr import Rapid_pipe

exe_path = os.path.join(plugin_dir, 'RapidOCR-json.exe')
img_dir = r'D:\Sysdate\Pictures\AI素材\qwenpaw'

# Start OCR engine
pipe = Rapid_pipe(exe_path, {"ensureAscii": 1})

# Process each image
images = sorted(os.listdir(img_dir))
for img_name in images:
    if not img_name.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp')):
        continue
    img_path = os.path.join(img_dir, img_name)
    print(f'\n===== {img_name} =====')
    try:
        result = pipe.run(img_path)
        if result and 'data' in result:
            for item in result['data']:
                if isinstance(item, list):
                    for block in item:
                        if isinstance(block, dict) and 'text' in block:
                            print(block['text'])
                        elif isinstance(block, str):
                            print(block)
                elif isinstance(item, dict) and 'text' in item:
                    print(item['text'])
        elif result and 'code' in result and result['code'] == 100:
            print('(No text detected)')
        else:
            print(f'(Unexpected result: {str(result)[:200]})')
    except Exception as e:
        print(f'[Error] {e}')

pipe.exit()
