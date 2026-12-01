"""Final-image guard: native overworld data is never translation storage."""
START, END = 0x172CB8, 0x1786F8


def verify(image, original):
    if image[START:END] != original[START:END]:
        first = next(i for i in range(START, END) if image[i] != original[i])
        raise ValueError(f'native overworld data modified at file {first:#x}')
    return dict(start=hex(START), end=hex(END), bytes_preserved=END-START)
