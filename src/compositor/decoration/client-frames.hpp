#ifndef CLIENT_FRAMES_HPP
#define CLIENT_FRAMES_HPP

#include <functional>
#include <map>
#include <optional>
#include <vector>

struct wl_display;
struct wl_global;
struct wlr_surface;

namespace wf
{
// mavernix_frame_v1 state per surface, kept while the client's frame object lives
class client_frames_t
{
  public:
    using changed_t = std::function<void (wlr_surface*)>;
    struct frame_t;

    client_frames_t(wl_display *display, changed_t changed);
    ~client_frames_t();

    // empty when the client said nothing for this surface
    std::optional<bool> joined(wlr_surface *surface) const;
    std::vector<wlr_surface*> surfaces() const;

    void set(frame_t *frame, bool joined);
    void attach(frame_t *frame);
    void forget(frame_t *frame, bool announce);

  private:
    wl_global *global;
    changed_t changed;
    std::map<wlr_surface*, frame_t*> frames;
};
}

#endif
