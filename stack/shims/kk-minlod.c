// kosmickrisp build 20261128 was compiled with a macos 27 deployment target, so its
// "if (@available(macOS 27, *))" check around -[MTLTextureViewDescriptor setMinLOD:] is always true.
// on macos 26 the selector does not exist and the driver dies in vkCreateImageView.
// this adds a do-nothing version of the selector before the driver loads, which is what
// the check would have done. load it with DYLD_INSERT_LIBRARIES. not needed on macos 27.
#include <objc/runtime.h>

static void set_min_lod(id self, SEL cmd, float lod)
{
}

static float min_lod(id self, SEL cmd)
{
    return 0.0f;
}

__attribute__((constructor)) static void add_missing_selectors(void)
{
    // linking against Metal makes sure the class is registered before this runs
    Class view_desc = objc_getClass("MTLTextureViewDescriptor");
    if (!view_desc)
        return;
    // class_addMethod does nothing when the class already has the method
    class_addMethod(view_desc, sel_registerName("setMinLOD:"), (IMP)set_min_lod, "v@:f");
    class_addMethod(view_desc, sel_registerName("minLOD"), (IMP)min_lod, "f@:");
}
