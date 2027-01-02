#pragma once

// whether a window still answers, from looks now and then at whether its last question is open
// looks are counted rather than time, so a compositor that stalls or sleeps blames nobody
class answers_t
{
  public:
    enum class news_t
    {
        none,
        hangs,
        answers,
    };

    static constexpr int looks_to_answer = 4;
    static constexpr int looks_of_rest = 4;

    // X11 programs may not know the question, those count once they have answered one
    explicit answers_t(bool knows_the_question) : knows(knows_the_question)
    {
    }

    // whether to ask now, which is then done, one that rests is asked after it
    bool ask()
    {
        wanted = !asked && rest > 0;
        if (asked || wanted)
        {
            return false;
        }
        asked = true;
        looks = 0;
        return true;
    }

    // whether it is time to ask with nothing new to cause it
    bool due() const
    {
        return !asked && rest == 0 && (hangs_now || wanted);
    }

    // open until it has answered, expired when nobody waits for the answer any more
    news_t look(bool open, bool expired)
    {
        if (!asked)
        {
            rest = rest > 0 ? rest - 1 : 0;
            return news_t::none;
        }
        if (!open && !expired)
        {
            const bool hung = hangs_now;
            asked = hangs_now = false;
            knows = true;
            rest = looks_of_rest;
            return hung ? news_t::answers : news_t::none;
        }
        asked = !expired;
        ++looks;
        if (hangs_now || !knows || looks < looks_to_answer)
        {
            return news_t::none;
        }
        hangs_now = true;
        return news_t::hangs;
    }

    bool hangs() const
    {
        return hangs_now;
    }

    // nothing to look at until it is asked again
    bool idle() const
    {
        return !asked && !hangs_now && !wanted && rest == 0;
    }

  private:
    bool knows;
    bool asked = false;
    bool wanted = false;
    bool hangs_now = false;
    int looks = 0;
    int rest = 0;
};
