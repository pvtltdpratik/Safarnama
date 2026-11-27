"""Private file storage on local disk, outside /static. Files are only ever served through an authorised route."""
import os
import secrets

from flask import current_app
from werkzeug.utils import secure_filename

DOC_TYPES = {
    'application/pdf': '.pdf', 'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp',
}
PHOTO_TYPES = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}
MAX_DOC_BYTES = 10 * 1024 * 1024
MAX_PHOTO_BYTES = 5 * 1024 * 1024

# File signatures, so a renamed executable cannot pass as a PDF or image.
MAGIC = {
    'application/pdf': [b'%PDF-'],
    'image/jpeg': [b'\xff\xd8\xff'],
    'image/png': [b'\x89PNG\r\n\x1a\n'],
    'image/webp': [b'RIFF'],
}


class UploadError(ValueError):
    pass


def _sniff(head):
    for ctype, sigs in MAGIC.items():
        if any(head.startswith(s) for s in sigs):
            if ctype == 'image/webp' and head[8:12] != b'WEBP':
                continue
            return ctype
    return None


def save_upload(file_storage, folder_key, allowed, max_bytes):
    """Validates and stores an upload. Returns (stored_name, content_type, size, safe_original_name)."""
    if not file_storage or not file_storage.filename:
        raise UploadError('Choose a file to upload.')
    data = file_storage.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise UploadError(f'The file is larger than {max_bytes // 1048576} MB.')
    if not data:
        raise UploadError('The file is empty.')
    ctype = _sniff(data[:16])
    if ctype not in allowed:
        raise UploadError('That file type is not supported. Use ' + ', '.join(sorted({v.strip('.').upper() for v in allowed.values()})) + '.')
    stored = secrets.token_hex(16) + allowed[ctype]
    directory = current_app.config[folder_key]
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, stored), 'wb') as fh:
        fh.write(data)
    original = secure_filename(file_storage.filename) or f'document{allowed[ctype]}'
    return stored, ctype, len(data), original[:200]


def path_for(folder_key, stored_name):
    directory = current_app.config[folder_key]
    path = os.path.realpath(os.path.join(directory, stored_name))
    if not path.startswith(os.path.realpath(directory) + os.sep):
        raise UploadError('Invalid file reference.')
    return path


def delete_file(folder_key, stored_name):
    try:
        os.remove(path_for(folder_key, stored_name))
    except FileNotFoundError:
        pass
