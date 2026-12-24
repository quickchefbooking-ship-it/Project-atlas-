import struct

from atlas_media.generate import _local_placeholder


def test_local_placeholder_writes_valid_png_without_pillow(tmp_path):
    output = tmp_path / "placeholder.png"
    result = _local_placeholder("Professor fallback image", output)

    assert result == str(output)
    data = output.read_bytes()
    assert data.startswith(bytes((137, 80, 78, 71, 13, 10, 26, 10)))
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (1280, 720)
    assert data[-12:] == bytes((0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96, 130))
