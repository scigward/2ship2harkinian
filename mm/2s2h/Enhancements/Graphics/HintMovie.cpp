#include "HintMovie.h"

#include <algorithm>
#include <cstdio>
#include <memory>

#include <fast/resource/type/Texture.h>
#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/type/Blob.h>

#define PL_MPEG_IMPLEMENTATION
#include <pl_mpeg.h>

static const int WIDTH = 400, HEIGHT = 240;
static std::shared_ptr<Ship::Blob> sFile;
static size_t sRead;
static plm_video_t* sVideo;

// The decoder moves the bytes in its buffer, so it gets copies of small pieces and not the file itself
static void Load(plm_buffer_t* buffer, void*) {
    const size_t size = std::min<size_t>(sFile->Data.size() - sRead, 0x4000);
    if (size == 0) {
        plm_buffer_signal_end(buffer);
        return;
    }
    plm_buffer_write(buffer, (uint8_t*)sFile->Data.data() + sRead, size);
    sRead += size;
}

bool HintMovie_Open(const char* path) {
    HintMovie_Close();
    sFile = std::static_pointer_cast<Ship::Blob>(
        Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource(path));
    if (sFile == nullptr) {
        return false;
    }
    sRead = 0;
    plm_buffer_t* buffer = plm_buffer_create_with_capacity(PLM_BUFFER_DEFAULT_SIZE);
    plm_buffer_set_load_callback(buffer, Load, nullptr);
    sVideo = plm_video_create_with_buffer(buffer, true);
    return HintMovie_Next();
}

bool HintMovie_Next() {
    plm_frame_t* frame = sVideo != nullptr ? plm_video_decode(sVideo) : nullptr;
    auto texture = std::static_pointer_cast<Fast::Texture>(
        Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource("mm3d/ui/movie"));
    if (frame == nullptr || texture == nullptr || frame->width != WIDTH || frame->height != HEIGHT) {
        return false;
    }
    plm_frame_to_rgba(frame, texture->ImageData, WIDTH * 4);
    return true;
}

void HintMovie_Close() {
    if (sVideo != nullptr) {
        plm_video_destroy(sVideo);
        sVideo = nullptr;
    }
    sFile = nullptr;
}
