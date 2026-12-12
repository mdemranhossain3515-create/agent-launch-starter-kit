# ভাই, আগে এটা পড়ুন (শুধু আপনার জন্য, GitHub এ দেবেন না)

জিপে দুইটা ফোল্ডার:

- `agent-launch-starter-kit/` → আসল রেপো (GitHub এ public)।
- `_private-notes/` → GitHub এ **দেবেন না**।

## v4 এ কী নতুন

- এজেন্টরা এখন **সাধারণ ভাষায়** কথা বোঝে, `/bounty ...` কমান্ডও চলে।
  - bounty: `python react`, `beginner rust`, `paid solidity top 10`, `more`, `how do I claim a bounty?`
  - price: `how is btc doing?`, `bnb vs fet`, `2 bnb in usd`, `market`, `tell me when fet drops below 0.2`, `alert eth up 5%`
  - echo: `echo hello`, `reverse hello`, `what is Agent Launch?`, `how do I add an agent?`
- Grok এর CI ফিক্স (`base_agent.py` এ event loop) রেখে দেওয়া হয়েছে।
- README নতুন করে সাজানো (ব্যাজ, উদাহরণ, ডায়াগ্রাম), CONTRIBUTING আর CHANGELOG যোগ হয়েছে।
- `hosted/` ফাইলগুলো এখন `scripts/build_hosted.py` দিয়ে তৈরি, তাই হাতে বদলাবেন না।

## এখন কী করবেন (ক্রমে)

1. জিপ থেকে নতুন ফাইলগুলো আগের মতো আপনার ZipPush দিয়ে রেপোতে দিন।
2. `.gitignore` আর `.env.example` হাতে বানান: `06_DOTFILES_MANUAL.md` দেখুন।
3. Actions ট্যাবে সবুজ ✔ দেখুন। লাল হলে লাল ধাপের error আমাকে পাঠান।
4. GitHub রেপোর About (ডান পাশে ⚙) এ description আর topics দিন: `07_GITHUB_ABOUT.md` দেখুন।
5. `hosted/` থেকে নতুন ফাইল Agentverse এ পেস্ট করে চালান: `05_HOSTED_STEPS_BN.md` দেখুন।
6. সব ঠিক থাকলে Questbook এ জমা দিন: `questbook form fields` ফাইল দেখুন।

## সৎ কথা

- ১০৬টা টেস্ট আমার স্যান্ডবক্সে পাস করেছে, কিন্তু ডামি লাইব্রেরি দিয়ে। আসল পরীক্ষা GitHub Actions এ।
- API key কখনো চ্যাটে বা GitHub এ দেবেন না।
