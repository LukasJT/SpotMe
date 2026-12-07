import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createBrowserHandler, createPasswordExchange} from '../../apps/api/browser.mjs';

const site = 'https://spotme.example';
const accessToken = 'example.access.token';

function fixture() {
  let clock = 1000;
  let calls = 0;
  const exchange = createPasswordExchange({url:'https://project.example',apiKey:'sample-key',fetchToken:async (url,init)=>{
    calls++;
    assert.equal(url.href,'https://project.example/auth/v1/token?grant_type=password');
    assert.equal(init.headers.apikey,'sample-key');
    assert.equal(init.redirect,'error');
    const {email,password} = JSON.parse(init.body);
    if (password !== 'sample passphrase' || email !== 'member@example.test') return new Response(null,{status:400});
    return Response.json({access_token:accessToken,refresh_token:'private-refresh',expires_in:60});
  }});
  const app = createBrowserHandler({origin:site,exchange,verify:async token=>token === accessToken,
    chat:async request=>{
      assert.equal(request.headers.get('authorization'),`Bearer ${accessToken}`);
      assert.equal(request.headers.get('cookie'),null);
      if (request.method === 'POST') assert.deepEqual(await request.json(),{body:'test'});
      return Response.json({ok:true});
    },now:()=>clock});
  const call = (path,{method='GET',origin=site,cookie,body}={})=>{
    const headers = {origin};
    if (cookie) headers.cookie = cookie;
    if (body) headers['content-type'] = 'application/json';
    return app(new Request(site+path,{method,headers,body:body && JSON.stringify(body)}));
  };
  const login = (params={})=>call('/browser/sign-in',{method:'POST',body:{email:'member@example.test',password:'sample passphrase'},...params});
  return {call,login,advance:amount=>{clock+=amount;},calls:()=>calls};
}

test('browser sessions use opaque cookies, rotate on sign-in, and revoke on sign-out',async()=>{
  const {call,login,advance,calls} = fixture();
  assert.equal((await call('/v1/matches')).status,401);
  assert.equal((await login({origin:'https://elsewhere.example'})).status,403);
  assert.equal(calls(),0);
  assert.equal((await login({body:{email:'member@example.test',password:'wrong'}})).status,401);
  const response = await login();
  assert.equal(response.status,204);
  assert.equal(await response.text(),'');
  const header = response.headers.get('set-cookie');
  assert.match(header,/^__Host-spotme=[\da-f]{64}; Max-Age=60; Path=\/; HttpOnly; SameSite=Strict; Secure$/);
  assert.ok(!header.includes(accessToken));
  const old = header.split(';')[0];
  const second = (await login({cookie:old})).headers.get('set-cookie').split(';')[0];
  assert.notEqual(old,second);
  assert.equal((await call('/v1/matches',{cookie:old})).status,401);
  assert.equal((await call('/v1/matches',{cookie:second})).status,200);
  assert.equal((await call('/v1/matches/test/messages',{cookie:second,method:'POST',origin:'https://elsewhere.example',body:{body:'test'}})).status,403);
  assert.equal((await call('/v1/matches/test/messages',{cookie:second,method:'POST',body:{body:'test'}})).status,200);
  const signOut = await call('/browser/sign-out',{cookie:second,method:'POST'});
  assert.equal(signOut.status,204);
  assert.match(signOut.headers.get('set-cookie'),/Max-Age=0/);
  assert.equal((await call('/v1/matches',{cookie:second})).status,401);
  const third = (await login()).headers.get('set-cookie').split(';')[0];
  advance(60_001);
  assert.equal((await call('/v1/matches',{cookie:third})).status,401);
});

test('signup and email confirmation are origin-checked and never return provider tokens',async()=>{
  const calls=[];
  const {createEmailRegistration}=await import('../../apps/api/browser.mjs');
  const register=createEmailRegistration({url:'https://project.example',apiKey:'sample-key',fetchAuth:async (url,init)=>{
    const data=JSON.parse(init.body);
    calls.push([url.pathname,data]);
    assert.equal(init.headers.apikey,'sample-key');
    assert.equal(init.redirect,'error');
    if (url.pathname.endsWith('/signup')) {
      return data.email.startsWith('existing') ? new Response(null,{status:422}) : Response.json({id:'pending'});
    }
    if (data.token!=='123456') return new Response(null,{status:403});
    return Response.json({access_token:'private.access.token',refresh_token:'private-refresh'});
  }});
  const handler=createBrowserHandler({origin:site,register});
  const post=(path,data,origin=site)=>handler(new Request(site+path,{method:'POST',
    headers:{origin,'content-type':'application/json'},body:JSON.stringify(data)}));
  assert.deepEqual(await (await handler(new Request(site+'/browser/options'))).json(),{registration:true,recovery:false});
  const payload={email:'new@example.test',password:'a test password'};
  assert.equal((await post('/browser/sign-up',payload,'https://elsewhere.example')).status,403);
  assert.equal((await post('/browser/sign-up',{...payload,password:'too short'})).status,422);
  assert.equal(calls.length,0);
  for (const email of [payload.email,'existing@example.test']) {
    const response=await post('/browser/sign-up',{...payload,email});
    assert.equal(response.status,204);
    assert.equal(await response.text(),'');
    assert.equal(response.headers.has('set-cookie'),false);
  }
  assert.equal((await post('/browser/confirm-email',{email:payload.email,code:'000000'})).status,422);
  const confirmed=await post('/browser/confirm-email',{email:payload.email,code:'123456'});
  assert.deepEqual(calls.at(-1),['/auth/v1/verify',{email:payload.email,token:'123456',type:'email'}]);
  assert.equal(confirmed.status,204);
  assert.equal(await confirmed.text(),'');
  assert.equal(confirmed.headers.has('set-cookie'),false);
  const disabled=createBrowserHandler({origin:site});
  assert.deepEqual(await (await disabled(new Request(site+'/browser/options'))).json(),{registration:false,recovery:false});
});

test('password recovery is uniform, verifies the code, changes the password, and revokes sessions',async()=>{
  const {createPasswordRecovery}=await import('../../apps/api/browser.mjs');
  const calls=[];
  let password='old password!!';
  const recovery=createPasswordRecovery({url:'https://project.example',apiKey:'sample-key',fetchAuth:async (url,init)=>{
    const data=JSON.parse(init.body);
    calls.push([init.method,url.pathname+url.search,data,init.headers.authorization]);
    assert.equal(init.headers.apikey,'sample-key');
    assert.equal(init.redirect,'error');
    if (url.pathname==='/auth/v1/recover') return data.email.startsWith('unknown') ? new Response(null,{status:404}) : Response.json({});
    if (url.pathname==='/auth/v1/verify') {
      assert.equal(data.type,'recovery');
      return data.token==='654321' ? Response.json({access_token:'recovery.access.token',refresh_token:'private-refresh'}) : new Response(null,{status:403});
    }
    if (url.pathname==='/auth/v1/user') {
      assert.equal(init.headers.authorization,'Bearer recovery.access.token');
      if (data.password.includes('weak')) return new Response(null,{status:422});
      password=data.password;
      return Response.json({id:'member'});
    }
    if (url.pathname==='/auth/v1/logout') return new Response(null,{status:204});
    return new Response(null,{status:500});
  }});
  const handler=createBrowserHandler({origin:site,recovery});
  const post=(path,data,origin=site)=>handler(new Request(site+path,{method:'POST',
    headers:{origin,'content-type':'application/json'},body:JSON.stringify(data)}));
  assert.deepEqual(await (await handler(new Request(site+'/browser/options'))).json(),{registration:false,recovery:true});

  assert.equal((await post('/browser/forgot-password',{email:'member@example.test'},'https://elsewhere.example')).status,403);
  assert.equal((await post('/browser/forgot-password',{email:'not-an-email'})).status,422);
  assert.equal((await post('/browser/forgot-password',{email:'member@example.test',extra:true})).status,422);
  assert.equal(calls.length,0);
  for (const email of ['member@example.test','unknown@example.test']) {
    const response=await post('/browser/forgot-password',{email});
    assert.equal(response.status,204);
    assert.equal(await response.text(),'');
  }

  const reset={email:'member@example.test',code:'654321',password:'a new passphrase'};
  assert.equal((await post('/browser/reset-password',{...reset,password:'short'})).status,422);
  assert.equal((await post('/browser/reset-password',{...reset,code:'12345'})).status,422);
  calls.length=0;
  assert.equal((await post('/browser/reset-password',{...reset,code:'000000'})).status,422);
  assert.equal(calls.length,1);
  assert.equal(password,'old password!!');
  const weak=await post('/browser/reset-password',{...reset,password:'weak weak weak'});
  assert.deepEqual([weak.status,(await weak.json()).error],[422,'weak_password']);
  calls.length=0;
  const done=await post('/browser/reset-password',reset);
  assert.equal(done.status,204);
  assert.equal(await done.text(),'');
  assert.match(done.headers.get('set-cookie'),/Max-Age=0/);
  assert.equal(password,'a new passphrase');
  assert.deepEqual(calls.map(([method,path])=>[method,path]),
    [['POST','/auth/v1/verify'],['PUT','/auth/v1/user'],['POST','/auth/v1/logout?scope=global']]);
  assert.equal(calls.at(-1)[3],'Bearer recovery.access.token');

  const disabled=createBrowserHandler({origin:site});
  assert.equal((await disabled(new Request(site+'/browser/forgot-password',{method:'POST',
    headers:{origin:site,'content-type':'application/json'},body:JSON.stringify({email:'member@example.test'})}))).status,404);
});
