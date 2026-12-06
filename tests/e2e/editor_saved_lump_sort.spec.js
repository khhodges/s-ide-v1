'use strict';
const {test,expect}=require('@playwright/test');

test('saved LUMP picker sorts by name or compile date without opening an artifact',async({page})=>{
    const row=(name,date)=>({abstraction:name,compiled_at:date,lump_version:1,
        token:name,filename:name+'.lump',binary_hash:'a'.repeat(64)});
    await page.route('**/api/lumps/list',route=>route.fulfill({json:[
        row('Zeta',1800000000),row('alpha',1700000000),
        row('heap.counter',1900000000),row('Undated',null)
    ]}));
    await page.goto('/simulator/?debug=1#editor');
    const editor=page.locator('#asmEditor');
    await expect(editor).toBeVisible();
    const before=await editor.inputValue();
    await page.locator('#editorSavedLumpPicker > summary').click();
    const buttons=page.locator('#editorSavedLumpChoices button');
    await expect(buttons).toHaveText(['alpha · v1','heap.counter · v1','Undated · v1','Zeta · v1']);
    await page.getByLabel('Sort saved LUMPs',{exact:true}).selectOption('compiled');
    await expect(buttons).toHaveText(['heap.counter · v1','Zeta · v1','alpha · v1','Undated · v1']);
    await expect(buttons.first()).toHaveAttribute('title',/^Compiled: 2030/);
    await expect(buttons.last()).toHaveAttribute('title','Compilation date unknown');
    await expect(editor).toHaveValue(before);
});

test('saved heap.counter opens Advance from the real library picker',async({page,request})=>{
    const rows=await (await request.get('/api/lumps/list')).json();
    const counter=rows.find(row=>row.abstraction==='heap.counter' &&
        !row.archived && row.current!==false);
    expect(counter,'Counter must actually be saved, not only available as source').toBeTruthy();
    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(new URL(r.url()).pathname);
    });
    await page.goto('/simulator/?debug=1#editor');
    await page.locator('#editorSavedLumpPicker > summary').click();
    const button=page.locator('#editorSavedLumpChoices button').filter({hasText:/^heap\.counter(?: · v\d+)?$/});
    await expect(button).toBeVisible();
    await button.click();
    await expect(page.locator('#asmEditor')).toHaveValue(/abstraction heap\.counter \{[\s\S]*method Advance\(\)/);
    await expect(page.locator('#asmEditor')).not.toHaveValue(/diagnostic\.Helper|\bCALL\b|Left|Right/);
    await expect(page.locator('#asmEditor')).toHaveValue(/IADD DR1, DR0, #0/);
    await expect(page.locator('#editorSavedLumpPicker')).not.toHaveAttribute('open','');
    expect(writes.filter(path=>/namespace|boot|wukong/.test(path))).toEqual([]);
});
