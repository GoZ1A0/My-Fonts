"""Page homography and conservative local deformation correction."""
import cv2
import numpy as np


def manual_rectify(image, manifest, dpi, points):
    source = np.float32([p['source'] for p in points])
    target = np.float32([p['target'] for p in points]) * (dpi / 25400)
    if len(source) < 4 or not np.isfinite(source).all() or not np.isfinite(target).all():
        raise ValueError('至少需要四个有效且分散的对应点。')
    matrix, _ = cv2.findHomography(source, target, 0)
    page_area=manifest['width_um']*manifest['height_um']*(dpi/25400)**2
    if (matrix is None or not np.isfinite(matrix).all() or
            cv2.contourArea(cv2.convexHull(source)) < image.size * 0.05 or
            cv2.contourArea(cv2.convexHull(target)) < page_area*.05):
        raise ValueError('控制点不能集中或共线。')
    shape = (round(manifest['width_um'] * dpi / 25400), round(manifest['height_um'] * dpi / 25400))
    normalized = cv2.warpPerspective(image, matrix, shape, borderValue=255)
    mapped = cv2.perspectiveTransform(source[None], matrix)[0]
    controls = np.column_stack((target, mapped - target))
    if len(points) > 4:
        normalized, info = remap_controls(normalized, controls, dpi)
    else:
        info = {'applied': False, 'reason': 'four_point_homography'}
    return normalized, matrix, {'manual': True, 'controls': len(points), 'dewarp': info}


def displacement_field(points, shape, dpi):
    height, width = shape
    grid_y, grid_x = np.mgrid[0:height:complex(0, 40), 0:width:complex(0, 32)]
    bandwidth = 22 * dpi / 25.4
    weights = np.exp(-((grid_x[..., None] - points[:, 0]) ** 2 +
                       (grid_y[..., None] - points[:, 1]) ** 2) / (2 * bandwidth ** 2))
    total = weights.sum(axis=2)
    dx = (weights * points[:, 2]).sum(axis=2) / np.maximum(total, 1e-8)
    dy = (weights * points[:, 3]).sum(axis=2) / np.maximum(total, 1e-8)
    confidence = np.minimum(total, 1)
    dx *= confidence
    dy *= confidence
    return (cv2.resize(dx.astype('float32'), (width, height), interpolation=cv2.INTER_CUBIC),
            cv2.resize(dy.astype('float32'), (width, height), interpolation=cv2.INTER_CUBIC))


def remap_controls(image, controls, dpi):
    dx, dy = displacement_field(controls, image.shape, dpi)
    if max(float(abs(dx).max()), float(abs(dy).max())) > dpi / 25.4 * 5:
        raise ValueError('局部变形超过 5 mm，请重新扫描。')
    dx_y, dx_x = np.gradient(dx)
    dy_y, dy_x = np.gradient(dy)
    determinant = (1 + dx_x) * (1 + dy_y) - dx_y * dy_x
    if determinant.min() < 0.4:
        raise ValueError('控制点造成折叠或过度压缩，请调整控制点。')
    y, x = np.indices(image.shape, dtype='float32')
    corrected = cv2.remap(image, x + dx, y + dy, cv2.INTER_LINEAR, borderValue=255)
    return corrected, {'applied': True, 'controls': controls.tolist(),
                        'max_shift_mm': float(np.hypot(dx, dy).max() * 25.4 / dpi)}


def auto_dewarp(image, reference, page, dpi):
    factor = min(1, 1500 / max(image.shape))
    small = cv2.resize(image, None, fx=factor, fy=factor)
    template = cv2.resize(reference, (small.shape[1], small.shape[0]))
    allowed = np.zeros_like(template)
    scale = dpi / 25400 * factor
    # Track only printed outer corners. Handwritten interiors cannot become anchors.
    for char in page['characters']:
        for cell in [char['reference_cell'], *char['cells']]:
            x, y, w, h = cell['outer_rect']
            for px, py in [(x, y), (x+w, y), (x, y+h), (x+w, y+h)]:
                cv2.circle(allowed, (round(px*scale), round(py*scale)), 5, 255, -1)
    corners = cv2.goodFeaturesToTrack(template, 600, .05, 8, mask=allowed)
    if corners is None or len(corners) < 24:
        return image, {'applied': False, 'reason': 'insufficient_printed_anchors'}
    found, status, _ = cv2.calcOpticalFlowPyrLK(template, small, corners, None, winSize=(21,21), maxLevel=3)
    back, valid, _ = cv2.calcOpticalFlowPyrLK(small, template, found, None, winSize=(21,21), maxLevel=3)
    good = status.ravel().astype(bool) & valid.ravel().astype(bool)
    good &= np.linalg.norm(back[:,0]-corners[:,0], axis=1) < .7
    source, observed = corners[good,0] / factor, found[good,0] / factor
    shift = observed - source
    good = np.linalg.norm(shift, axis=1) < dpi / 25.4 * 4
    source, shift = source[good], shift[good]
    if len(source) < 24 or np.percentile(np.linalg.norm(shift, axis=1), 75) < .8:
        return image, {'applied': False, 'reason': 'no_reliable_local_distortion'}
    controls = np.column_stack((source, shift))
    training, heldout = controls[1::2], controls[::2]
    dx, dy = displacement_field(training, image.shape, dpi)
    x = np.clip(heldout[:,0].astype(int), 0, image.shape[1]-1)
    y = np.clip(heldout[:,1].astype(int), 0, image.shape[0]-1)
    before = np.mean(np.linalg.norm(heldout[:,2:], axis=1))
    after = np.mean(np.linalg.norm(heldout[:,2:] - np.column_stack((dx[y,x],dy[y,x])), axis=1))
    if after >= before * .8:
        return image, {'applied': False, 'reason': 'validation_did_not_improve'}
    corrected, info = remap_controls(image, controls, dpi)
    info.update(validation_before_px=float(before), validation_after_px=float(after))
    return corrected, info
