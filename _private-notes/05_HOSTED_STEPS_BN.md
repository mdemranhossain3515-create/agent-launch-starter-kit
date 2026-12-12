# লাইভ এজেন্ট বানানো: ফোন থেকে (Agentverse hosted)

কম্পিউটার লাগবে না। ফোনের ব্রাউজারে agentverse.ai খুলুন। বোতাম ছোট দেখালে "Desktop site" চালু করুন।

## একটা এজেন্টের জন্য

1. agentverse.ai তে লগইন → **Agents** ট্যাব → **+ Launch an Agent**।
2. Hosted/Blank ধরনের এজেন্ট বাছুন। নাম দিন (`bounty-finder`)। ৩টা keyword দিন।
3. **Build** ট্যাবে `agent.py` এর সব কোড মুছে দিন।
4. `hosted/bounty_finder.py` এর **পুরো** ফাইল কপি করে পেস্ট করুন। Save → **Start**।
   (অন্য ফাইল `agent.py` এর পাশে থাকলে ঝামেলা নেই, ওগুলো না ছুঁলেই হবে।)
5. **Overview** ট্যাবে `hosted/readmes/bounty-finder.md` এর লেখা README ঘরে পেস্ট করুন।
6. **Chat with Agent** চাপুন এবং সাধারণ ভাষায় লিখুন।

## কী লিখে পরীক্ষা করবেন

- bounty: `python react` → `more` → `beginner rust` → `what is a bounty?`
- price: `how is btc doing?` → `bnb vs fet` → `2 bnb in usd` → `market` → `tell me when bnb hits 700` → `alerts`
- echo: `echo hello` → `what is Agent Launch?` → `history`

## বাকি দুটো

- `echo_agent.py` → নাম `echo-agent`
- `price_alert.py` → নাম `price-alert`

## সৎ কথা

- আসল Agentverse এ চলবে কিনা প্রথমবার চালালেই বোঝা যাবে। না চললে লগের error কপি করে আমাকে দিন।
- হোস্টেড সার্ভার থেকে GitHub বা Binance এ কল যায় কিনা আমি নিশ্চিত না।
- আগের ফাইল পুরোনো। নতুন `hosted/` এর ফাইলগুলো দিয়ে `agent.py` বদলে দিন।
