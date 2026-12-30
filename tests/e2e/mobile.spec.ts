import { test, expect } from "@playwright/test";

const sizes = [[320,568],[568,320],[375,667],[667,375],[390,844],[844,390],
  [430,932],[932,341],[688,839],[768,1024],[1024,768],[1366,1024],[1024,1366],[390,844]];

for (const hand_size of [13,16]) test(`rotate live ${hand_size}-tile table`, async ({page, request}) => {
  const api = "http://localhost:8010/api/v1/rooms";
  const response = await request.post(api, {data:{type:"PRIVATE",config:{
    hand_size, bot_levels:[null,1,1,1], time_limit:null, bot_delay:0.2,
  }}});
  expect(response.ok()).toBeTruthy();
  const {room_id} = await response.json();
  await page.goto("/room/"+room_id);
  await page.getByLabel("暱稱").fill("測試");
  await page.getByRole("button",{name:"入座"}).click();
  await expect(page.getByText("邀請朋友")).toBeVisible();
  await page.getByRole("button",{name:"房主管理"}).click();
  const difficulty = page.getByLabel("座位 2 難度");
  await difficulty.selectOption("3");
  await expect(difficulty).toHaveValue("3");
  await page.getByLabel("關閉管理").click();
  expect((await request.post(api+"/"+room_id+"/start")).ok()).toBeTruthy();
  await expect(page.locator("canvas").first()).toBeVisible({timeout:30000});
  for (const [width,height] of sizes) {
    await page.setViewportSize({width,height});
    await expect.poll(async () => page.evaluate(() => {
      const canvas = document.querySelector("canvas")?.getBoundingClientRect();
      if (!canvas || Math.abs(canvas.width-innerWidth)>1 || Math.abs(canvas.height-innerHeight)>1) return "canvas";
      const boxes = Array.from(document.querySelectorAll("[data-seat-panel],[data-dice-compass],.mahjong-top-controls,.table-dock"))
        .map(el=>el.getBoundingClientRect());
      if (boxes.length !== 7) return "missing";
      for (const [i,a] of boxes.entries()) {
        if(a.left < -1 || a.right>innerWidth+1 || a.top < -1 || a.bottom>innerHeight+1) return "edge "+i;
        for (const b of boxes.slice(i+1)) {
          if(a.left<b.right && a.right>b.left && a.top<b.bottom && a.bottom>b.top) return "overlap "+i;
        }
      }
      return "";
    }), {message:width+"x"+height}).toBe("");
  }
  await page.getByLabel("牌桌選單").click();
  await expect(page.getByText("房間號碼",{exact:true})).toBeVisible();
  const mode = page.getByRole("checkbox",{name:"單擊出牌"});
  await expect(mode).not.toBeChecked();
  await mode.check();
  await page.getByRole("button",{name:"本把 AI 代打"}).click();
  await page.getByRole("button",{name:"接回手牌"}).click();
  await page.getByLabel("牌桌選單").click();
  await expect(mode).toBeChecked();
  await page.getByRole("button",{name:"房主管理"}).click();
  await page.getByRole("button",{name:"暫停牌局"}).click();
  await expect(page.getByText("牌局暫停")).toBeVisible();
  await page.getByRole("button",{name:"繼續牌局"}).click();
  await expect(page.getByText("牌局暫停")).toBeHidden();
  await page.getByRole("button",{name:"房主管理"}).click();
  page.once("dialog", d=>d.accept());
  await page.getByRole("button",{name:"解散房間"}).click();
  await expect(page.getByText("房間已解散")).toBeVisible();
});

test("Cantonese playback survives missing voices, stalled speech and muted tile sounds", async ({page, request}) => {
  await page.addInitScript(() => {
    localStorage.setItem("maijong.muted","1");
    Object.defineProperty(window, "speechSynthesis", {value:{
      getVoices: () => sessionStorage.stall ? [{lang:"zh-HK"}] : [],
      speak: () => { sessionStorage.speaking = "yes"; }, cancel: () => {},
    }});
    Object.defineProperty(window,"SpeechSynthesisUtterance",{value:class {}});
    const start = AudioBufferSourceNode.prototype.start;
    AudioBufferSourceNode.prototype.start = function(when, offset, duration) {
      if (this.buffer && this.buffer.duration > 20 && offset && duration && this.context.state === "running") {
        const sr = this.buffer.sampleRate;
        const data = this.buffer.getChannelData(0).subarray(offset*sr,(offset+duration)*sr);
        if (data.some(x=>Math.abs(x)>.05)) sessionStorage.plays = String(Number(sessionStorage.plays||0)+1);
      }
      start.call(this,when,offset,duration);
    };
  });
  const api = "http://localhost:8010/api/v1/rooms";
  const {room_id} = await (await request.post(api,{data:{type:"PRIVATE",config:{
    hand_size:13,bot_levels:[null,1,1,1],time_limit:null,bot_delay:.55,
  }}})).json();
  await page.goto("/room/"+room_id);
  await page.getByLabel("暱稱").fill("測試");
  await page.getByRole("button",{name:"入座"}).click();
  await expect(page.getByText("邀請朋友")).toBeVisible();
  await request.post(api+"/"+room_id+"/start");
  await expect(page.locator("canvas").first()).toBeVisible({timeout:30000});
  await page.waitForTimeout(3800);
  await page.getByLabel("牌桌選單").click();
  const plays = () => page.evaluate(()=>Number(sessionStorage.plays||0));
  await page.getByLabel("廣東話報牌").check();
  await expect.poll(plays).toBeGreaterThan(0);
  await page.evaluate(()=>{sessionStorage.stall="1"});
  await page.getByText("試聽九萬").click();
  await expect.poll(()=>page.evaluate(()=>sessionStorage.speaking)).toBe("yes");
  await expect.poll(plays).toBeGreaterThan(1);
  await page.getByLabel("用內置語音").check();
  await expect.poll(plays).toBeGreaterThan(2);
  const before = await plays();
  await page.getByRole("button",{name:"本把 AI 代打"}).click();
  await expect.poll(plays,{timeout:10000}).toBeGreaterThan(before);
});
