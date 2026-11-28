// Stage machinery responds to committed combat events. Projection keeps it behind the floor.
export function paintStageReaction(scene,ctx,view,age,worldX,reduced=false) {
  if(!['lantern-stage','melon-market','bamboo-hall','rain-tram'].includes(scene)) return;
  ctx.save();
  ctx.scale(view.width/720,view.height/300);
  ctx.lineCap='round'; ctx.lineJoin='round';
  const active=age>=0 && age<178;
  const pulse=active?(reduced?.64:Math.sin(Math.PI*Math.min(1,age/150))):0;
  function line(color,width,x,y,ex,ey) {
    ctx.strokeStyle=color;ctx.lineWidth=width;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(ex,ey);ctx.stroke();
  }
  function circle(fill,x,y,rad){
    ctx.fillStyle=fill;ctx.beginPath();ctx.arc(x,y,rad,0,Math.PI*2);ctx.fill();
  }
  if(scene==='lantern-stage'){
    const goal=worldX==null?360:view.x(worldX)*720/view.width;
    [126,589].forEach((lamp,i)=>{
      const aim=lamp+(goal-lamp)*pulse;
      ctx.fillStyle=active?'#fff1ae36':'#fff1ae12';ctx.beginPath();ctx.moveTo(lamp-5,62);
      ctx.lineTo(aim-24,147);ctx.lineTo(aim+24,147);ctx.lineTo(lamp+5,62);ctx.fill();
      circle('#efcf8a',lamp,61,6);line('#496172',2,lamp,28,lamp,54);
    });
  }else if(scene==='melon-market'){
    const fall=active?Math.min(1,Math.max(0,age-14)/26):0;
    const y=136+(reduced?1:Math.sin(age/10))*5*pulse;
    line('#3e5558',4,156,157,156,122);line('#e2c48d',4,130,y,182,272-y);
    circle('#bb7558',130,y+10,8);circle('#3f5260',130+fall*27,y+17+fall*9,4);
  }else if(scene==='bamboo-hall'){
    [180,360,540].forEach((x,i)=>{
      const lit=active && age>=i*24 && age<i*24+47;
      line('#49596b',3,x,119,x,155);circle(lit?'#ffe6ac':'#8293ab',x,118,lit?9:5);
      if(lit)line('#dfc9ad',2,x+11,117,x+24,111);
    });
  }else{
    for(let i=0;i<3;i++){
      const x=115+i*216;
      const beat=active?Math.max(0,1-Math.abs((age-i*13)%39-8)/10):0;
      line('#596976',3,x,125,x,150);circle(beat?'#e6c38d':'#aac0c4',x,122-(reduced?0:beat*6),6);
      if(beat){ctx.strokeStyle='#bde1df';ctx.lineWidth=1.5;ctx.beginPath();ctx.ellipse(x,150,8+10*beat,2+beat,0,0,Math.PI*2);ctx.stroke();}
    }
  }
  ctx.restore();
}
