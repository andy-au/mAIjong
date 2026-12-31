import {test,expect} from "@playwright/test";
import type {ActionRestriction,GameView,ServerMessage} from "../../frontend/lib/protocol";

for(const [width,height] of [[390,844],[844,390]])test(`private restriction explanations at ${width}x${height}`,async({page,request})=>{
  await page.setViewportSize({width,height});
  await page.addInitScript(()=>{
    const Socket=window.WebSocket;
    window.WebSocket=class extends Socket {
      constructor(url:string|URL,protocols?:string|string[]){
        super(url,protocols);
        if(!String(url).includes("/ws/game/"))return;
        let view:GameView|undefined;
        this.addEventListener("message",event=>{
          const frame=JSON.parse(event.data) as ServerMessage;
          const messages=frame.type==="BATCH" ? frame.payload.messages as ServerMessage[] : [frame];
          for(const m of messages)if(m.type==="STATE_UPDATE")view=m.payload as unknown as GameView;
        });
        window.addEventListener("test-restrictions",event=>{
          if(view)this.dispatchEvent(new MessageEvent("message",{data:JSON.stringify({type:"STATE_UPDATE",payload:{...view,action_restrictions:(event as CustomEvent).detail}})}));
        });
      }
    };
  });
  const api="http://localhost:8010/api/v1/rooms";
  const {room_id}=await(await request.post(api,{data:{type:"PRIVATE",config:{hand_size:16,bot_levels:[null,1,1,1],time_limit:null}}})).json();
  await page.goto("/room/"+room_id);
  await page.getByLabel("暱稱").fill("規則測試");
  await page.getByRole("button",{name:"入座"}).click();
  await expect(page.getByText("邀請朋友")).toBeVisible();
  await request.post(api+"/"+room_id+"/start");
  await expect(page.locator("canvas").first()).toBeVisible({timeout:30000});
  await page.waitForTimeout(3800);
  const update=(reasons:ActionRestriction[])=>page.evaluate(reasons=>window.dispatchEvent(new CustomEvent("test-restrictions",{detail:reasons})),reasons);
  await update([{code:"PASS_WIN",self_draw_blocked:true},{code:"PASS_PON"}]);
  await page.getByRole("button",{name:"操作限制：過水",exact:true}).click();
  const dialog=page.getByRole("dialog",{name:"操作限制",exact:true});
  await expect(dialog).toContainText("槓牌、補花不會解除");
  await expect(dialog).toContainText("輪到自己正常摸牌後解除");
  await update([{code:"PASS_WIN",self_draw_blocked:true,renewal:"winning_draw"}]);
  await expect(dialog).toContainText("要再過一圈");
  await update([{code:"PASS_WIN",self_draw_blocked:true,renewal:"await_draw"}]);
  await expect(dialog).toContainText("下次正常摸牌並出牌後才解除");
  await page.getByLabel("關閉操作限制").click();
  await update([{code:"MIN_POINTS",actual:2,required:3,unit:"faan"}]);
  await page.getByRole("button",{name:"操作限制：未達起糊",exact:true}).click();
  await expect(dialog).toContainText("目前 2 番，本桌要求至少 3 番");
  const box=await dialog.boundingBox();
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(box!.x+box!.width).toBeLessThanOrEqual(width);
  await update([]);
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("button",{name:/操作限制：/})).toHaveCount(0);
});
