"""Capture actual AppKit view rendering for light/dark visual review on macOS."""
import os
import tempfile
from pathlib import Path
from syntax_relay import mac_native as m

def capture(view,path):
    view.displayIfNeeded()
    bounds=view.bounds()
    bitmap=view.bitmapImageRepForCachingDisplayInRect_(bounds)
    if bitmap is None:raise RuntimeError("AppKit could not render the view")
    view.cacheDisplayInRect_toBitmapImageRep_(bounds,bitmap)
    data=bitmap.representationUsingType_properties_(m.A.NSBitmapImageFileTypePNG,{})
    if data is None or not data.writeToFile_atomically_(str(path),True):raise RuntimeError("PNG capture failed")
    if path.stat().st_size<1500:raise RuntimeError("Empty visual capture")
    print(path.name,bitmap.pixelsWide(),bitmap.pixelsHigh(),path.stat().st_size,flush=True)

def main():
    dest=Path("native-visuals");dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        os.environ["SYNTAX_RELAY_MODELS"]=str(Path(t)/"models")
        app=m.A.NSApplication.sharedApplication()
        app.setActivationPolicy_(m.A.NSApplicationActivationPolicyRegular)
        r=m.Relay.alloc().init().setup(Path(t)/"settings.json")
        try:
            r.sampleAction_(None)
            r.showAction_(None)
            for name,appearance in [("light",m.A.NSAppearanceNameAqua),("dark",m.A.NSAppearanceNameDarkAqua)]:
                look=m.A.NSAppearance.appearanceNamed_(appearance)
                app.setAppearance_(look);r.window.setAppearance_(look)
                r.highlight_code()
                capture(r.window.contentView(),dest/f"workspace-{name}.png")
                r.simpleSettingsAction_(None);r.simple_preferences.setAppearance_(look)
                capture(r.simple_preferences.contentView(),dest/f"setup-{name}.png");r.simple_preferences.orderOut_(None)
                r.settingsAction_(None);r.preferences.setAppearance_(look)
                capture(r.preferences.contentView(),dest/f"settings-{name}.png")
                r.preferences.orderOut_(None)
                r.show_hud("Listening");r.hud.setAppearance_(look);r.hud.setAlphaValue_(1.)
                r.island.content.update_state("Listening",.75,"00:04")
                capture(r.hud.contentView(),dest/f"overlay-{name}.png")
                capture(r.island.content,dest/f"overlay-foreground-{name}.png")
                r.show_hud("Not copied · review");r.hud.setAlphaValue_(1.)
                capture(r.hud.contentView(),dest/f"review-{name}.png");r.hud.orderOut_(None)
        finally:r.shutdown()
if __name__=="__main__":main()
