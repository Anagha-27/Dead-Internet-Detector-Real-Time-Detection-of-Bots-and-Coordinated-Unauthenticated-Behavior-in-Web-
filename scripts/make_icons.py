import os
import struct
import zlib

def make_png(width, height, r, g, b, alpha=255):
    # PNG signature
    png_sig = b'\x89PNG\r\n\x1a\n'
    
    # IHDR chunk
    ihdr_data = struct.pack('!IIBBBBB', width, height, 8, 6, 0, 0, 0)
    ihdr_crc = zlib.crc32(b'IHDR' + ihdr_data)
    ihdr_chunk = struct.pack('!I', len(ihdr_data)) + b'IHDR' + ihdr_data + struct.pack('!I', ihdr_crc)
    
    # IDAT chunk
    line = bytes([0]) + bytes([r, g, b, alpha]) * width
    raw_data = line * height
    compressed_data = zlib.compress(raw_data)
    idat_crc = zlib.crc32(b'IDAT' + compressed_data)
    idat_chunk = struct.pack('!I', len(compressed_data)) + b'IDAT' + compressed_data + struct.pack('!I', idat_crc)
    
    # IEND chunk
    iend_crc = zlib.crc32(b'IEND')
    iend_chunk = struct.pack('!I', 0) + b'IEND' + struct.pack('!I', iend_crc)
    
    return png_sig + ihdr_chunk + idat_chunk + iend_chunk

os.makedirs('extension/icons', exist_ok=True)
sizes = [(16, 'extension/icons/icon16.png'), 
         (48, 'extension/icons/icon48.png'), 
         (128, 'extension/icons/icon128.png')]

# Modern indigo color theme (#6366f1)
for sz, filepath in sizes:
    data = make_png(sz, sz, 99, 102, 241, 255)
    with open(filepath, 'wb') as f:
        f.write(data)
print("Icons generated successfully.")
