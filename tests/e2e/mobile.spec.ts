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
});
