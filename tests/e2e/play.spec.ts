import {expect,test} from "@playwright/test";

const api="http://localhost:8010/api/v1/rooms";

for(const [size,name] of [[13,"香港十三張"],[16,"台灣十六張"]] as const) {
  test(`guest can create a named ${size}-tile table and inspect rules`,async({page})=>{
    await page.goto("/");
    await expect(page.getByRole("heading",{name:"雀龍",exact:true})).toBeVisible();
    await page.getByRole("button",{name,exact:true}).click();
    await page.getByLabel("開桌者名字").fill("開桌測試");
    const creating = page.waitForRequest(r => r.method() === "POST" && r.url() === api);
    await page.getByRole("button",{name:"開桌",exact:true}).click();
    expect((await creating).postDataJSON().config).toMatchObject({
      ruleset: size === 13 ? "hong_kong" : "taiwan", ruleset_version: 1, hand_size: size,
    });
    await page.waitForURL(/\/room\//);
    await expect(page.getByRole("heading",{name:"等待開局"})).toBeVisible();
    await expect(page.getByRole("list").getByText("開桌測試",{exact:true})).toBeVisible();
    await page.getByRole("button",{name:"開始",exact:true}).click();
    await expect(page.locator("canvas").first()).toBeVisible({timeout:30000});
    await page.getByLabel("牌桌選單").click();
    await page.getByRole("button",{name:"規則",exact:true}).click();
    await expect(page.getByRole("dialog",{name:"本桌規則"})).toContainText(name);
    await page.getByLabel("關閉規則").click();
    await expect(page.getByRole("dialog",{name:"本桌規則"})).toBeHidden();
  });
}

test("room-code join accepts a guest name without login",async({page,request})=>{
  const response=await request.post(api,{data:{type:"PRIVATE",config:{hand_size:16,bot_levels:[null,null,1,1]}}});
  expect(response.ok()).toBeTruthy();
  const {code}=await response.json();
  await page.goto("/");
  await page.getByLabel("加入時名字").fill("入桌測試");
  await page.getByLabel("六碼房間碼").fill(code);
  await page.getByRole("button",{name:"加入",exact:true}).click();
  await page.waitForURL(/\/room\//);
  await expect(page.getByRole("list").getByText("入桌測試",{exact:true})).toBeVisible();
  await expect(page.getByRole("heading",{name:"等待開局"})).toBeVisible();
});

test("invitation contains the current table link and code",async({page,request})=>{
  const {room_id,code}=await(await request.post(api,{data:{type:"PRIVATE",config:{bot_levels:[null,1,1,1]}}})).json();
  await page.goto("/room/"+room_id);
  await page.getByLabel("暱稱").fill("邀請測試");
  await page.getByRole("button",{name:"入座"}).click();
  await page.getByRole("button",{name:"邀請朋友"}).click();
  const dialog=page.getByRole("dialog",{name:"邀請朋友"});
  await expect(dialog).toContainText(code);
  await expect(dialog.locator("svg")).toBeVisible();
  const invitation=await dialog.getByRole("link",{name:"用 WhatsApp 邀請"}).getAttribute("href");
  expect(decodeURIComponent(invitation!)).toContain("/room/"+room_id);
  await page.getByLabel("關閉邀請").click();
  await expect(dialog).toBeHidden();
});

test("lobby keeps retired features hidden",async({page})=>{
  await page.goto("/");
  for(const label of [/快速配對/,/排位賽/,/每日補助/,/每日任務/,/AI 教練/,/單人練習/])
    await expect(page.getByRole("button",{name:label})).toHaveCount(0);
  await expect(page.getByLabel("六碼房間碼")).toBeVisible();
});

test("missing pages provide a working route back to the lobby",async({page})=>{
  const response=await page.goto("/page-that-does-not-exist");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading",{name:"找不到這個頁面"})).toBeVisible();
  await page.getByRole("link",{name:"回大廳"}).click();
  await expect(page.getByRole("heading",{name:"雀龍",exact:true})).toBeVisible();
});

test("no sound is started before a user gesture",async({page})=>{
  await page.addInitScript(()=>{
    const Native=window.AudioContext;
    window.AudioContext=class extends Native {
      constructor(options?:AudioContextOptions){super(options);sessionStorage.contexts=String(Number(sessionStorage.contexts||0)+1);}
    };
  });
  await page.goto("/");
  await page.waitForTimeout(700);
  expect(await page.evaluate(()=>Number(sessionStorage.contexts||0))).toBe(0);
});
