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

test("All calls use one system Cantonese voice even after voice list changes", async ({page, request}) => {
  const packs: string[] = [];
  page.on("request", r => { if (r.url().includes("cantonese-v")) packs.push(r.url()); });
  await page.addInitScript(() => {
    localStorage.setItem("maijong.muted","1");
    localStorage.setItem("quelong.pack","on");
    const synth = Object.assign(new EventTarget(), {
      getVoices: () => JSON.parse(sessionStorage.voices || "[]"),
      speak: (u: SpeechSynthesisUtterance) => {
        sessionStorage.played = (sessionStorage.played || "") + u.voice?.name + u.text + ",";
        const mode = sessionStorage.mode;
        delete sessionStorage.mode;
        if (mode === "silent") return;
        if (mode === "error") {
          u.onerror?.({error:"synthesis-failed"} as SpeechSynthesisErrorEvent);
          return;
        }
        u.onstart?.(new Event("start") as SpeechSynthesisEvent);
        if (mode !== "stuck") setTimeout(() => u.onend?.(new Event("end") as SpeechSynthesisEvent), 40);
      },
      cancel: () => { sessionStorage.cancels = String(Number(sessionStorage.cancels || 0)+1); },
      paused:false,
      resume() { this.paused = false; },
    });
    Object.defineProperty(window,"speechSynthesis",{value:synth});
    Object.defineProperty(window,"SpeechSynthesisUtterance",{value:class extends EventTarget {
      constructor(public text: string) {super();}
    }});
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
  await page.getByLabel("廣東話報牌").check();
  await expect(page.getByText(/找不到系統粵語/)).toBeVisible();
  await expect(page.getByLabel("用內置語音")).toHaveCount(0);
  await page.evaluate(() => {
    const voices = [{lang:"zh-CN",name:"M"},{lang:"zh-HK",name:"A"},{lang:"yue-HK",name:"B"}];
    sessionStorage.voices = JSON.stringify(voices);
    speechSynthesis.dispatchEvent(new Event("voiceschanged"));
    sessionStorage.voices = JSON.stringify(voices.reverse());
    speechSynthesis.dispatchEvent(new Event("voiceschanged"));
  });
  const played = () => page.evaluate(()=>sessionStorage.played || "");
  for (const [button,phrase] of [["試聽九萬","九萬"],["試聽上","鞝"],["試聽食糊","食滸"]]) {
    await page.getByText(button,{exact:true}).click();
    await expect.poll(played).toContain("A"+phrase+",");
  }
  // A lost start must retry once. A lost end must not replay the old tile.
  for (const mode of ["silent","error","stuck"]) {
    await page.evaluate(mode => {sessionStorage.mode=mode;sessionStorage.played="";},mode);
    await page.getByText("試聽九萬").click();
    await expect.poll(played).toContain("A九萬,");
    if (mode === "stuck") {
      await page.getByText("試聽上",{exact:true}).click();
      await expect.poll(played).toBe("A九萬,A鞝,");
    } else {
      await expect.poll(played).toBe("A九萬,A九萬,");
    }
  }
  await page.evaluate(() => {
    Object.assign(speechSynthesis,{paused:true});
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect.poll(()=>page.evaluate(()=>speechSynthesis.paused)).toBe(false);
  const before = await played();
  await page.getByRole("button",{name:"本把 AI 代打"}).click();
  await expect.poll(played,{timeout:10000}).not.toBe(before);
  expect((await played()).split(",").filter(Boolean).every((s:string)=>s.startsWith("A"))).toBeTruthy();
  expect(packs).toEqual([]);
});
