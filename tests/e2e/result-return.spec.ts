import {test,expect} from "@playwright/test";

for (const [width,height] of [[390,844],[844,390]]) {
  for (const kind of ["win","draw","final"]) {
    test(`${kind} result can reopen repeatedly at ${width}x${height}`,async({page})=>{
      await page.setViewportSize({width,height});
      await page.goto("/dev/result"+(kind==="win"?"":"?"+kind));
      const result=page.getByRole("dialog",{name:"本手結果"});
      await expect(result).toBeVisible();
      const detail=kind==="draw"?page.getByText("海底流局"):kind==="final"?page.getByText("最終名次"):result.locator("summary").filter({hasText:"清一色"});
      await expect(detail).toBeVisible({timeout:10000});
      for(let i=0;i<3;i++){
        await page.getByRole("button",{name:"看牌桌",exact:true}).click();
        await expect(result).toBeHidden();
        const back=page.getByRole("button",{name:"返回結算",exact:true});
        await expect(back).toBeVisible();
        const box=await back.boundingBox();
        expect(box).not.toBeNull();
        expect(box!.x).toBeGreaterThanOrEqual(0);
        expect(box!.x+box!.width).toBeLessThanOrEqual(width);
        await back.click();
        await expect(result).toBeVisible();
        await expect(back).toBeHidden();
        await expect(detail).toBeVisible();
        if(kind!=="draw")await expect(result.getByRole("img",{name:"春",exact:true})).toBeVisible();
      }
    });
  }
}
