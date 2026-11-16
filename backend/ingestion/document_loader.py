"""Read bounded uploaded bytes; never treat client filenames as filesystem paths."""


def load_upload(file, max_bytes: int) -> tuple[str, bytes]:
    filename = (file.filename or "document.txt").replace("\\", "/").rsplit("/", 1)[-1][:300]
    data = file.stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Tệp vượt giới hạn dung lượng")
    if not data:
        raise ValueError("Tệp rỗng")
    return filename, data
