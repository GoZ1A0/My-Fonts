"""Run pinned upstream SDT in a separate Python environment."""
import json
from pathlib import Path
import sys
import time


def run(request_file):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    import torch
    import torchvision.models

    config = json.loads(Path(request_file).read_text(encoding='utf-8'))
    sys.path.insert(0, config['repository'])
    # The complete SDT checkpoint contains both feature encoders.
    original_resnet = torchvision.models.resnet18
    torchvision.models.resnet18 = lambda **kwargs: original_resnet(pretrained=False)
    from models.model import SDT_Generator
    from utils.util import coords_render

    device = config.get('device', 'cpu')
    torch.set_num_threads(4)
    model = SDT_Generator(num_encoder_layers=2, num_head_layers=1,
                          wri_dec_layers=2, gly_dec_layers=2)
    model.load_state_dict(torch.load(config['checkpoint'], map_location='cpu'), strict=True)
    model.to(device).eval()
    styles = []
    for file in config['references']:
        image = Image.open(file).convert('L').resize((64, 64))
        styles.append(np.array(image, dtype=np.float32) / 255)
    if not styles:
        raise ValueError('缺少已确认的参考笔迹。')
    style_tensor = torch.from_numpy(np.stack(styles)).unsqueeze(0).unsqueeze(2).to(device)
    import pickle
    with open(config['content_file'], 'rb') as stream:
        contents = pickle.load(stream)
    output = Path(config['output'])
    output.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    torch.manual_seed(config.get('seed', 1234))
    with torch.no_grad():
        for char in config['characters']:
            if char not in contents:
                raise ValueError('模型内容字库不支持：' + char)
            content = torch.from_numpy(np.asarray(contents[char], dtype=np.float32) / 255).unsqueeze(0).unsqueeze(0).to(device)
            prediction = model.inference(style_tensor, content, 120)
            start = torch.tensor([[[0, 0, 1, 0, 0]]]).to(prediction)
            points = torch.cat((start, prediction), 1).cpu().numpy()[0]
            result = coords_render(points, split=True, width=256, height=256, thickness=8, board=1)
            destination = output / f'U{ord(char):06X}.png'
            temporary = destination.with_suffix('.tmp.png')
            result.save(temporary)
            temporary.replace(destination)
            print(json.dumps({'character': char, 'file': str(destination),
                              'elapsed': time.monotonic() - started, 'device': device}), flush=True)


if __name__ == '__main__':
    run(sys.argv[1])
