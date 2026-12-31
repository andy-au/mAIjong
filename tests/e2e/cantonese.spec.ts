import {test, expect} from "@playwright/test";
import pack from "../../frontend/lib/cantonese-pack.json";

const clips = pack.clips as Record<string, number[]>;
const api = "http://localhost:8010/api/v1/rooms";

test("Fixed calls preload once and play with no system speech, even with effects muted", async ({page,request}) => {
  const downloads: string[] = [];
  page.on("request",r=>{if(r.url().endsWith(pack.src)) downloads.push(r.url());});
  await page.addInitScript(() => {
    localStorage.setItem("maijong.muted","1");
    localStorage.removeItem("quelong.calls");
    const Socket = window.WebSocket;
    window.WebSocket = class extends Socket {
      constructor(url: string | URL, protocols?: string | string[]) {
        super(url, protocols);
        if (String(url).includes("/ws/game/")) window.addEventListener("test-call", event => {
          const {kind,tile}=(event as CustomEvent).detail;
          this.dispatchEvent(new MessageEvent("message",{data:JSON.stringify({type:"PLAYER_ACTION",
            payload:{event:{type:kind,tile,player:1}}})}));
        });
      }
    };

    Object.defineProperty(window,"speechSynthesis",{get(){throw Error("No system speech");}});
    const Native = window.AudioContext;
    window.AudioContext = class extends Native {
      createBufferSource() {
        const node = super.createBufferSource();
        const start = node.start.bind(node);
        node.start = (when=0,offset=0,duration) => {
          sessionStorage.played = JSON.stringify([...JSON.parse(sessionStorage.played || "[]"),offset]);
          start(when,offset,duration);
        };
        return node;
      }
    };
  });
  const {room_id} = await (await request.post(api,{data:{type:"PRIVATE",config:{
    hand_size:13,bot_levels:[null,1,1,1],time_limit:null,bot_delay:.55,
  }}})).json();
  await page.goto("/room/"+room_id);
  await page.getByLabel("暱稱").fill("錄音測試");
  await page.getByRole("button",{name:"入座"}).click();
  await expect(page.getByText("邀請朋友")).toBeVisible();
  await request.post(api+"/"+room_id+"/start");
  await expect(page.locator("canvas").first()).toBeVisible({timeout:30000});
  await page.waitForTimeout(3800);
  await page.getByLabel("牌桌選單").click();
  await page.getByLabel("廣東話報牌").check();
  await expect(page.getByText("固定廣東話錄音",{exact:true})).toBeVisible();
  const played = () => page.evaluate(()=>JSON.parse(sessionStorage.played || "[]") as number[]);
  await expect.poll(played).toContain(clips["0"][0]);
  await expect(page.getByRole("button",{name:/試聽/})).toHaveCount(0);
  for (const key of ["8","CHI","HU"]) {
    await page.evaluate(key=>window.dispatchEvent(new CustomEvent("test-call",{detail:{
      kind:key==="8"?"DISCARD":key,tile:key==="8"?8:null,
    }})),key);
    await expect.poll(played).toContain(clips[key][0]);
  }
  await page.waitForTimeout(1100);
  await page.evaluate(()=>{
    sessionStorage.played="[]";
    for(const kind of ["DISCARD","CHI","HU"])
      window.dispatchEvent(new CustomEvent("test-call",{detail:{kind,tile:kind==="DISCARD"?8:null}}));
  });
  await expect.poll(played).toEqual([clips["8"][0],clips.HU[0]]);
  await page.getByLabel("廣東話報牌").uncheck();
  const before=await played();
  await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
  await page.waitForTimeout(650);
  expect(await played()).toEqual(before);
  expect(downloads).toHaveLength(1);
});

test("Fixed media still plays when Web Audio is blocked and a failed download can retry", async ({page,request})=>{
  let requests=0;
  await page.route("**"+pack.src,route=>++requests===1 ? route.abort() : route.continue());
  await page.addInitScript(()=>{
    localStorage.removeItem("quelong.calls");
    const Socket = window.WebSocket;
    window.WebSocket = class extends Socket {
      constructor(url: string | URL, protocols?: string | string[]) {
        super(url, protocols);
        if (String(url).includes("/ws/game/")) window.addEventListener("test-call", event => {
          const {kind,tile}=(event as CustomEvent).detail;
          this.dispatchEvent(new MessageEvent("message",{data:JSON.stringify({type:"PLAYER_ACTION",
            payload:{event:{type:kind,tile,player:1}}})}));
        });
      }
    };

    Object.defineProperty(window,"AudioContext",{value:class {constructor(){throw new DOMException("Blocked","SecurityError");}}});
    Object.defineProperty(window,"speechSynthesis",{get(){throw Error("No speech");}});
    const play=HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play=function(){
      if(this.src.includes("cantonese-fixed")) sessionStorage.fixedMedia="1";
      return play.call(this);
    };
  });
  const errors: string[]=[];
  page.on("pageerror",e=>errors.push(e.message));
  const {room_id}=await (await request.post(api,{data:{type:"PRIVATE",config:{
    hand_size:16,bot_levels:[null,1,1,1],time_limit:null,
  }}})).json();
  await page.goto("/room/"+room_id);
  await page.getByLabel("暱稱").fill("相容測試");
  await page.getByRole("button",{name:"入座"}).click();
  await expect(page.getByText("邀請朋友")).toBeVisible();
  await request.post(api+"/"+room_id+"/start");
  await expect(page.locator("canvas").first()).toBeVisible({timeout:30000});
  await page.waitForTimeout(3800);
  await page.getByLabel("牌桌選單").click();
  await page.getByLabel("廣東話報牌").check();
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent("test-call",{detail:{kind:"DISCARD",tile:8}})));
  await expect.poll(()=>page.evaluate(()=>sessionStorage.fixedMedia)).toBe("1");
  expect(requests).toBeGreaterThan(1);
  expect(errors).toEqual([]);
});
