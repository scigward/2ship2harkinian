#include "HintMovie.h"

// ponytail: Windows only, because it plays H.264 without a new library. Other systems need a decoder here
#ifdef _WIN32

#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <shlwapi.h>
#include <wrl/client.h>

#include <algorithm>
#include <memory>

#include <fast/resource/type/Texture.h>
#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/type/Blob.h>

#pragma comment(lib, "mfplat.lib")
#pragma comment(lib, "mfreadwrite.lib")
#pragma comment(lib, "mfuuid.lib")
#pragma comment(lib, "shlwapi.lib")

using Microsoft::WRL::ComPtr;

static const LONG WIDTH = 400, HEIGHT = 240;
static const DWORD VIDEO = (DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM;
static ComPtr<IMFSourceReader> sReader;

bool HintMovie_Open(const char* path) {
    HintMovie_Close();
    auto file = std::static_pointer_cast<Ship::Blob>(
        Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource(path));
    // Another part of the program often starts COM first, which is fine
    static bool sStarted = (CoInitializeEx(NULL, COINIT_MULTITHREADED), SUCCEEDED(MFStartup(MF_VERSION)));
    if (file == nullptr || !sStarted) {
        return false;
    }

    ComPtr<IStream> stream;
    stream.Attach(SHCreateMemStream((const BYTE*)file->Data.data(), (UINT)file->Data.size()));
    ComPtr<IMFByteStream> bytes;
    ComPtr<IMFAttributes> options;
    ComPtr<IMFMediaType> type;
    // The reader turns the pictures of the decoder into RGB
    if (stream == nullptr || FAILED(MFCreateMFByteStreamOnStream(stream.Get(), &bytes)) ||
        FAILED(MFCreateAttributes(&options, 1)) ||
        FAILED(options->SetUINT32(MF_SOURCE_READER_ENABLE_VIDEO_PROCESSING, TRUE)) ||
        FAILED(MFCreateSourceReaderFromByteStream(bytes.Get(), options.Get(), &sReader)) ||
        FAILED(MFCreateMediaType(&type)) || FAILED(type->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Video)) ||
        FAILED(type->SetGUID(MF_MT_SUBTYPE, MFVideoFormat_RGB32)) ||
        FAILED(sReader->SetCurrentMediaType(VIDEO, NULL, type.Get()))) {
        HintMovie_Close();
        return false;
    }
    return HintMovie_Next();
}

bool HintMovie_Next() {
    ComPtr<IMFSample> sample;
    while (sReader != nullptr && sample == nullptr) {
        DWORD flags = 0;
        if (FAILED(sReader->ReadSample(VIDEO, 0, NULL, &flags, NULL, &sample)) ||
            (flags & (MF_SOURCE_READERF_ENDOFSTREAM | MF_SOURCE_READERF_ERROR))) {
            return false;
        }
    }
    auto texture = std::static_pointer_cast<Fast::Texture>(
        Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource("mm3d/ui/movie"));
    ComPtr<IMFMediaBuffer> buffer;
    ComPtr<IMFMediaType> type;
    BYTE* data;
    DWORD size;
    if (sample == nullptr || texture == nullptr || FAILED(sReader->GetCurrentMediaType(VIDEO, &type)) ||
        FAILED(sample->ConvertToContiguousBuffer(&buffer)) || FAILED(buffer->Lock(&data, NULL, &size))) {
        return false;
    }
    // A picture with a negative stride starts with its last line
    LONG stride = (LONG)MFGetAttributeUINT32(type.Get(), MF_MT_DEFAULT_STRIDE, WIDTH * 4);
    bool fits = std::abs(stride) == WIDTH * 4 && size >= WIDTH * 4 * HEIGHT;
    for (LONG y = 0; fits && y < HEIGHT; y++) {
        const BYTE* in = data + (stride < 0 ? HEIGHT - 1 - y : y) * WIDTH * 4;
        BYTE* out = texture->ImageData + y * WIDTH * 4;
        for (LONG x = 0; x < WIDTH; x++, in += 4, out += 4) {
            out[0] = in[2];
            out[1] = in[1];
            out[2] = in[0];
            out[3] = 255;
        }
    }
    buffer->Unlock();
    return fits;
}

void HintMovie_Close() {
    sReader.Reset();
}

#else

bool HintMovie_Open(const char* path) {
    return false;
}

bool HintMovie_Next() {
    return false;
}

void HintMovie_Close() {
}

#endif
