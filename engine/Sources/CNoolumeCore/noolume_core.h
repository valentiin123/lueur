// C ABI of core/ffi. Keep in sync with core/ffi/src.
#pragma once
#include <stdint.h>

typedef struct NoolumeScene NoolumeScene;

typedef struct {
    float position[3];
    float normal[3];
    float color[3];
} NoolumeVertex;

typedef struct {
    float view_projection[16];
    float inverse_view_projection[16];
    float light_view_projection[16];
    float eye[3];
    float sun_direction[3];
} NoolumeCamera;

NoolumeScene *noolume_scene_new(uint32_t seed, uint32_t resolution);
void noolume_scene_free(NoolumeScene *scene);
const NoolumeVertex *noolume_scene_vertices(const NoolumeScene *scene, uint32_t *count);
const uint32_t *noolume_scene_indices(const NoolumeScene *scene, uint32_t *count);
NoolumeCamera noolume_camera(uint32_t seed, float time, float aspect);
void noolume_frame_stats(const float *frame_ms, uint32_t count, float *fps, float *worst_ms);
