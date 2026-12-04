BANDS = ((0, 20), (20, 40), (40, 60), (60, 80), (80, 100))


def band(dial):
    return min(4, dial // 20)


def features(dial, progress):
    region = band(dial)
    return [float(progress), *(float(region == idx) for idx in range(1, 5))]
