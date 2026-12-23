const pptxgen = require('pptxgenjs');
const React = require('react'); const RDS = require('react-dom/server'); const sharp = require('sharp');
const fa = require('react-icons/fa');
const { applyTheme } = require('/root/.claude/skills/synced/1a22ac66-2e12-4480-bb2e-195557d13f62_4b1dbd61-984d-41e2-8d39-757034587c7e/pptx/scripts/apply_theme.js');

const THEME = { name: 'Plympton Pickleball', headFontFace: 'Arial', bodyFontFace: 'Calibri',
  colors: { dk1:'0B1A2C', lt1:'FFFFFF', dk2:'0B2A52', lt2:'EEF4FB', accent1:'1F5FA8', accent2:'D9F03A', accent3:'F26B38', accent4:'D9A565', accent5:'4A5B6E', accent6:'8FA312', hlink:'1F5FA8', folHlink:'0B2A52' } };
const HEX = THEME.colors;

async function icon(name, color) {
  const svg = RDS.renderToStaticMarkup(React.createElement(fa[name], { color: '#' + color, size: 256 }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return 'image/png;base64,' + buf.toString('base64');
}

(async () => {
  const pres = new pptxgen();
  pres.layout = 'LAYOUT_16x9';
  pres.title = 'Plympton Pickleball 60+ marketing strategy';
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const W = 10;

  const footer = (dark) => ([
    { text: { text: 'Plympton Pickleball 60+  ·  Marketing strategy', options: { x: 0.5, y: 5.2, w: 6, h: 0.3, fontSize: 10, color: dark ? C.background2 : C.accent5, margin: 0 } } },
  ]);
  pres.defineSlideMaster({ title: 'TITLE_DARK', background: { color: HEX.dk2 },
    objects: [
      { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 1.5, w: 5.6, h: 1.9, fontSize: 40, bold: true, color: C.background1, fontFace: THEME.headFontFace, valign: 'bottom', align: 'left', margin: 0 }, text: '' } },
      { placeholder: { options: { name: 'body', type: 'body', x: 0.6, y: 3.55, w: 5.4, h: 1.0, fontSize: 18, color: C.accent2, valign: 'top', align: 'left', margin: 0 }, text: '' } },
    ] });
  pres.defineSlideMaster({ title: 'CONTENT', background: { color: HEX.lt1 },
    objects: [
      { placeholder: { options: { name: 'title', type: 'title', x: 0.5, y: 0.35, w: 9, h: 0.75, fontSize: 28, bold: true, color: C.text2, fontFace: THEME.headFontFace, valign: 'top', align: 'left', margin: 0 }, text: '' } },
      ...footer(false),
    ], slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: C.accent5, align: 'right' } });
  pres.defineSlideMaster({ title: 'CONTENT_DARK', background: { color: HEX.dk2 },
    objects: [
      { placeholder: { options: { name: 'title', type: 'title', x: 0.5, y: 0.35, w: 9, h: 0.75, fontSize: 28, bold: true, color: C.background1, fontFace: THEME.headFontFace, valign: 'top', align: 'left', margin: 0 }, text: '' } },
      ...footer(true),
    ], slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: C.background2, align: 'right' } });

  const ball = (s, x, y, d, name) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: C.accent2 }, line: { type: 'none' }, objectName: name });
    const dots = [[.28,.3],[.55,.22],[.42,.55],[.7,.5],[.3,.72],[.6,.78]];
    dots.forEach(([a,b],i)=> s.addShape(pres.shapes.OVAL, { x: x + a*d - d*.05, y: y + b*d - d*.05, w: d*.1, h: d*.1, fill: { color: C.accent6 }, line: { type: 'none' }, objectName: name + ' hole ' + (i+1) }));
  };
  const iconCircle = async (s, ic, x, y, d, bg, fg, name) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: bg }, line: { type: 'none' }, objectName: name + ' circle' });
    s.addImage({ data: await icon(ic, fg), x: x + d*.25, y: y + d*.25, w: d*.5, h: d*.5, objectName: name + ' icon', altText: name });
  };
  const T = (s, text, o) => s.addText(text, { isTextBox: true, margin: 0, color: C.text1, fontSize: 14, valign: 'top', ...o });

  // 1 Title
  pres.addSection({ title: 'Introduction' });
  let s = pres.addSlide({ masterName: 'TITLE_DARK', sectionTitle: 'Introduction' });
  s.addText('Plympton Pickleball 60+ marketing strategy', { placeholder: 'title' });
  s.addText('How to find 16 regular players by the end of August 2027', { placeholder: 'body' });
  // court drawing on right
  s.addShape(pres.shapes.RECTANGLE, { x: 6.6, y: 0, w: 3.4, h: 5.625, fill: { color: C.accent1 }, line: { type: 'none' }, objectName: 'Court field' });
  s.addShape(pres.shapes.RECTANGLE, { x: 7.0, y: 0.5, w: 2.6, h: 4.6, fill: { type: 'none' }, line: { color: C.background1, width: 3 }, objectName: 'Court outline' });
  s.addShape(pres.shapes.LINE, { x: 7.0, y: 2.8, w: 2.6, h: 0, line: { color: C.background1, width: 5 }, objectName: 'Net' });
  s.addShape(pres.shapes.LINE, { x: 7.0, y: 2.1, w: 2.6, h: 0, line: { color: C.background1, width: 2 }, objectName: 'Kitchen line top' });
  s.addShape(pres.shapes.LINE, { x: 7.0, y: 3.5, w: 2.6, h: 0, line: { color: C.background1, width: 2 }, objectName: 'Kitchen line bottom' });
  s.addShape(pres.shapes.LINE, { x: 8.3, y: 0.5, w: 0, h: 1.6, line: { color: C.background1, width: 2 }, objectName: 'Centre line top' });
  s.addShape(pres.shapes.LINE, { x: 8.3, y: 3.5, w: 0, h: 1.6, line: { color: C.background1, width: 2 }, objectName: 'Centre line bottom' });
  ball(s, 8.55, 1.15, 0.6, 'Ball');
  T(s, 'Prepared December 2026', { x: 0.6, y: 4.9, w: 5, h: 0.3, fontSize: 11, color: C.background2 });
  s.addNotes('This deck sets out how to fill a weekly over-60s pickleball session in Plympton. The aim is 16 regular players within about three months of launching in May 2027.');

  // 2 Opportunity
  pres.addSection({ title: 'The opportunity' });
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'The opportunity' });
  s.addText('Demand is there, but nothing local for over-60s', { placeholder: 'title' });
  const stats = [['≈200','on the existing Plymouth club\'s waiting list (as reported to us)'],['12','courts at Plymouth Life Centre, about 20 minutes\' drive and not aimed at beginners'],['0','regular over-60s pickleball sessions in Plympton that we could find']];
  stats.forEach((st,i)=>{ const x=0.5+i*3.05;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.4, w: 2.85, h: 2.6, rectRadius: 0.15, fill: { color: i===0?C.accent2:C.background2 }, line: { type: 'none' }, objectName: 'Stat card '+(i+1) });
    T(s, st[0], { x: x+0.25, y: 1.6, w: 2.4, h: 1.0, fontSize: 54, bold: true, fontFace: THEME.headFontFace, color: i===0?C.text1:C.accent1, objectName: 'Stat number '+(i+1) });
    T(s, st[1], { x: x+0.25, y: 2.7, w: 2.4, h: 1.2, fontSize: 14, objectName: 'Stat label '+(i+1) });
  });
  T(s, 'The gap is a session that is close to home, friendly and welcoming to beginners, with paddles provided and no waiting list.', { x: 0.5, y: 4.25, w: 9, h: 0.7, fontSize: 16, bold: true, color: C.text2 });
  s.addNotes('The 200 waiting-list figure was reported by someone on the list. We could not check it independently. Plymouth Life Centre does offer pickleball, which shows there is demand in the city.');

  // 3 Goal funnel
  pres.addSection({ title: 'Goal and audience' });
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Goal and audience' });
  s.addText('The goal: 16 regulars by the end of August 2027', { placeholder: 'title' });
  s.addChart(pres.charts.BAR, [{ name: 'People', labels: ['Hear about it','Join the interest list','Come to a free taster','Become regulars'], values: [300,60,30,16] }], {
    x: 0.4, y: 1.25, w: 5.6, h: 3.7, barDir: 'bar', catAxisOrientation: 'maxMin', chartColors: [HEX.accent1,HEX.accent1,HEX.accent1,HEX.accent3],
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFontSize: 14, dataLabelColor: HEX.dk1, dataLabelFontFace: '+mn-lt',
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 13, catAxisLabelFontFace: '+mn-lt', valAxisHidden: true, valGridLine: { style: 'none' }, catGridLine: { style: 'none' },
    showLegend: false, barGapWidthPct: 45, showTitle: false, valAxisMaxVal: 360, objectName: 'Funnel chart' });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.3, y: 1.3, w: 3.2, h: 3.6, rectRadius: 0.15, fill: { color: C.background2 }, line: { type: 'none' }, objectName: 'Funnel explanation card' });
  T(s, [
    { text: 'How the numbers work', options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
    { text: 'About 1 in 5 people who hear about it register interest.', options: { bullet: true, breakLine: true } },
    { text: 'Half of those come to a taster.', options: { bullet: true, breakLine: true } },
    { text: 'Half of the taster players keep coming.', options: { bullet: true, breakLine: true } },
    { text: 'So we need to reach about 300 people. That\'s very achievable in Plympton.', options: { bullet: true } },
  ], { x: 6.55, y: 1.5, w: 2.8, h: 3.3, paraSpaceAfter: 6 });
  s.addNotes('These conversion rates are planning assumptions, not measured figures. Track the real numbers from the taster day onwards and adjust.');

  // 4 Personas
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Goal and audience' });
  s.addText('Four kinds of people we\'re talking to', { placeholder: 'title' });
  const per = [['FaSun','The new retiree','Aged 60 to 67, newly free during the week, and wants routine, fitness and friends.','"Something to get me out of the house."'],
    ['FaRunning','The former racquet player','Aged 65 to 75. Used to play tennis or badminton, but their knees prefer a smaller court now.','"I miss playing properly."'],
    ['FaHourglassHalf','The waitlister','Already keen and stuck on a waiting list. This is the quickest group to win over.','"I\'ve been waiting months."'],
    ['FaUserFriends','The couple','Partners looking for something active and sociable to do together.','"Something we can both do."']];
  for (let i=0;i<4;i++){ const x=0.5+i*2.3, p=per[i];
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.3, w: 2.1, h: 3.65, rectRadius: 0.15, fill: { color: C.background2 }, line: { type: 'none' }, objectName: 'Persona card '+(i+1) });
    await iconCircle(s, p[0], x+0.2, 1.5, 0.65, C.accent1, HEX.lt1, 'Persona '+(i+1));
    T(s, p[1], { x: x+0.2, y: 2.28, w: 1.75, h: 0.6, fontSize: 15, bold: true, color: C.text2 });
    T(s, p[2], { x: x+0.2, y: 2.9, w: 1.75, h: 1.3, fontSize: 13 });
    T(s, p[3], { x: x+0.2, y: 4.25, w: 1.75, h: 0.6, fontSize: 12, italic: true, color: C.accent5 });
  }
  s.addNotes('Start with the waitlisters, because they already want to play. Then reach new retirees through friends, U3A and Facebook.');

  // 5 Message
  pres.addSection({ title: 'Message and channels' });
  s = pres.addSlide({ masterName: 'CONTENT_DARK', sectionTitle: 'Message and channels' });
  s.addText('One message, said everywhere', { placeholder: 'title' });
  T(s, 'Friendly pickleball for over-60s in Plympton. No waiting list, paddles provided, first session free.', { x: 0.5, y: 1.3, w: 5.4, h: 2.2, fontSize: 26, bold: true, fontFace: THEME.headFontFace, color: C.accent2 });
  const proofs = [['FaGraduationCap','You can learn it in an hour'],['FaHeart','It\'s gentle on the joints'],['FaMapMarkerAlt','It\'s five minutes from home'],['FaCoffee','There\'s tea afterwards']];
  for (let i=0;i<4;i++){ const y=1.3+i*0.9;
    await iconCircle(s, proofs[i][0], 6.3, y, 0.6, C.accent2, HEX.dk2, 'Proof '+(i+1));
    T(s, proofs[i][1], { x: 7.1, y: y+0.12, w: 2.4, h: 0.4, fontSize: 15, color: C.background1, valign: 'middle' });
  }
  T(s, 'Use these exact words on every poster, post and flyer, and when talking to people. Repeating them is what makes people remember.', { x: 0.5, y: 3.9, w: 5.4, h: 0.9, fontSize: 14, color: C.background2 });

  // 6 Channels chart
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Message and channels' });
  s.addText('Lead with people, not adverts', { placeholder: 'title' });
  const ch = ['Word of mouth','Partner groups','Free taster days','Local Facebook groups','Posters and flyers','Local press and radio','Nextdoor','Paid Facebook ads'];
  const sc = [10,9,8,7,6,5,4,2];
  s.addChart(pres.charts.BAR, [{ name: 'Return for effort', labels: ch, values: sc }], {
    x: 0.4, y: 1.2, w: 5.6, h: 3.85, barDir: 'bar', catAxisOrientation: 'maxMin', chartColors: [HEX.accent3], showValue: true, dataLabelPosition: 'outEnd', dataLabelFontSize: 12, dataLabelColor: HEX.dk1, dataLabelFontFace: '+mn-lt',
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 12, catAxisLabelFontFace: '+mn-lt', valAxisHidden: true, valAxisMaxVal: 11.5, valGridLine: { style: 'none' }, catGridLine: { style: 'none' }, showLegend: false, barGapWidthPct: 40,
    showTitle: true, title: 'Expected return for effort (score out of 10)', titleFontSize: 12, titleColor: HEX.accent5, titleFontFace: '+mn-lt', objectName: 'Channel chart' });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.3, y: 1.3, w: 3.2, h: 3.6, rectRadius: 0.15, fill: { color: C.background2 }, line: { type: 'none' }, objectName: 'Channel notes card' });
  T(s, [
    { text: 'Why this order', options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
    { text: 'Over-60s trust recommendations from friends and groups they already belong to.', options: { bullet: true, breakLine: true } },
    { text: 'Local Facebook groups are free and well read in Plympton.', options: { bullet: true, breakLine: true } },
    { text: 'Only pay for adverts if the interest list stalls, and cap the spend at £30.', options: { bullet: true } },
  ], { x: 6.55, y: 1.5, w: 2.8, h: 3.3, paraSpaceAfter: 6 });
  s.addNotes('The scores are a planning judgement, not measured data. Review them after the first month using the "how did you hear about us" question on the sign-up form.');

  // 7 Partners
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Message and channels' });
  s.addText('Six partners who can send us players', { placeholder: 'title' });
  const parts = [['FaListUl','The existing Plymouth club','Ask them to share our details with their waiting list. It helps them with their backlog.'],
    ['FaUsers','Plymouth U3A','Ask for a slot in their newsletter, and offer members a taster session.'],
    ['FaHandsHelping','Age UK Plymouth','Ask them to list us as a local activity for over-60s.'],
    ['FaClinicMedical','GP social prescribers','Ask surgeries to recommend us as a gentle, sociable form of exercise.'],
    ['FaChurch','Churches and community halls','Ask for noticeboard space and a mention in newsletters. They might have a hall too.'],
    ['FaSchool','Hele\'s and Plympton Academy','Ask for a feature in the school newsletter for grandparents.']];
  for (let i=0;i<6;i++){ const col=i%3,row=Math.floor(i/3), x=0.5+col*3.05, y=1.3+row*1.85;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.85, h: 1.65, rectRadius: 0.12, fill: { color: C.background2 }, line: { type: 'none' }, objectName: 'Partner card '+(i+1) });
    await iconCircle(s, parts[i][0], x+0.18, y+0.2, 0.5, C.accent1, HEX.lt1, 'Partner '+(i+1));
    T(s, parts[i][1], { x: x+0.8, y: y+0.2, w: 1.9, h: 0.5, fontSize: 14, bold: true, color: C.text2, valign: 'middle' });
    T(s, parts[i][2], { x: x+0.18, y: y+0.8, w: 2.5, h: 0.8, fontSize: 12 });
  }

  // 8 Phases
  pres.addSection({ title: 'The plan' });
  s = pres.addSlide({ masterName: 'CONTENT_DARK', sectionTitle: 'The plan' });
  s.addText('Four phases to a full hall', { placeholder: 'title' });
  const ph = [['February to April','Build the list',['Set up a Facebook page','Put posters up and hand out flyers','Contact partners','Collect website sign-ups']],
    ['May','Launch',['A free taster day in half term','A story for local press and radio','Photos on the day','The first weekly session']],
    ['June to August','Fill the hall',['Bring-a-friend weeks','4-session blocks','Outdoor summer sessions','A weekly Facebook post']],
    ['September onwards','Keep them coming',['A WhatsApp group','A monthly social','A friendly ladder competition','A second session']]];
  ph.forEach((p,i)=>{ const x=0.5+i*2.3;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.3, w: 2.1, h: 3.65, rectRadius: 0.15, fill: { color: i===1?C.accent2:C.accent1 }, line: { type: 'none' }, objectName: 'Phase card '+(i+1) });
    const fg = i===1?C.text1:C.background1;
    T(s, p[0], { x: x+0.2, y: 1.5, w: 1.75, h: 0.3, fontSize: 12, bold: true, color: i===1?C.text2:C.accent2 });
    T(s, p[1], { x: x+0.2, y: 1.85, w: 1.8, h: 0.65, fontSize: 16, bold: true, fontFace: THEME.headFontFace, color: fg });
    T(s, p[2].map((t,k)=>({ text: t, options: { bullet: true, breakLine: k<p[2].length-1 } })), { x: x+0.2, y: 2.6, w: 1.8, h: 2.3, fontSize: 13, color: fg, paraSpaceAfter: 5 });
  });

  // 9 Taster day
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'The plan' });
  s.addText('The free taster day is the launch', { placeholder: 'title' });
  const run = [['10:00','Welcome, tea, name badges and a quick health form'],['10:15','A gentle warm-up together'],['10:25','Learn the basics in 15 minutes: the serve, the kitchen and scoring'],['10:40','Play short doubles games on 4 courts'],['11:40','Tea and biscuits, then sign up for the weekly session'],['12:00','Pack away and send a thank-you message']];
  run.forEach((r,i)=>{ const y=1.3+i*0.6;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y, w: 0.95, h: 0.45, rectRadius: 0.1, fill: { color: i===3?C.accent3:C.accent1 }, line: { type: 'none' }, objectName: 'Time '+(i+1) });
    T(s, r[0], { x: 0.5, y, w: 0.95, h: 0.45, fontSize: 14, bold: true, color: C.background1, align: 'center', valign: 'middle' });
    T(s, r[1], { x: 1.65, y, w: 4.3, h: 0.45, fontSize: 14, valign: 'middle' });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.3, y: 1.3, w: 3.2, h: 3.6, rectRadius: 0.15, fill: { color: C.accent2 }, line: { type: 'none' }, objectName: 'Taster tips card' });
  T(s, [
    { text: 'Make it count', options: { bold: true, fontSize: 16, breakLine: true } },
    { text: 'Hold it in the May half term, when the school hall is free during the day.', options: { bullet: true, breakLine: true } },
    { text: 'Invite the local paper and radio.', options: { bullet: true, breakLine: true } },
    { text: 'Have a friend take photos, with everyone\'s consent.', options: { bullet: true, breakLine: true } },
    { text: 'Collect every name for the WhatsApp group.', options: { bullet: true } },
  ], { x: 6.55, y: 1.5, w: 2.8, h: 3.3, paraSpaceAfter: 6, color: C.text1 });
  T(s, 'Example timings for a morning session', { x: 0.5, y: 4.95, w: 5, h: 0.25, fontSize: 10, color: C.accent5 });

  // 10 Content & photography
  pres.addSection({ title: 'Content' });
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Content' });
  s.addText('A simple weekly rhythm, with real photos', { placeholder: 'title' });
  const cal = [['Monday','Rule of the week','Explain one rule in plain English, such as the kitchen'],['Wednesday','Meet the players','A photo and one line from a regular player'],['Friday','This week\'s session','Who\'s playing, spaces left, and how to book'],['After each session','Photo of the day','Laughter, a rally, or tea afterwards']];
  cal.forEach((c,i)=>{ const y=1.3+i*0.9;
    T(s, c[0], { x: 0.5, y, w: 1.5, h: 0.4, fontSize: 13, bold: true, color: C.accent1 });
    T(s, c[1], { x: 2.0, y, w: 3.6, h: 0.35, fontSize: 15, bold: true, color: C.text2 });
    T(s, c[2], { x: 2.0, y: y+0.36, w: 3.6, h: 0.4, fontSize: 13, color: C.accent5 });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.0, y: 1.3, w: 3.5, h: 3.6, rectRadius: 0.15, fill: { color: C.text2 }, line: { type: 'none' }, objectName: 'Photography card' });
  await iconCircle(s, 'FaCamera', 6.25, 1.5, 0.55, C.accent2, HEX.dk2, 'Photography');
  T(s, 'Photo shot list', { x: 6.95, y: 1.55, w: 2.4, h: 0.45, fontSize: 16, bold: true, color: C.background1, valign: 'middle' });
  T(s, ['A rally at the net','Laughing between points','Kit close-ups on the blue court','Tea afterwards','A first lesson','Golden hour outdoors'].map((t,k,a)=>({ text: t, options: { bullet: true, breakLine: k<a.length-1 } })), { x: 6.25, y: 2.2, w: 3.1, h: 1.9, fontSize: 13, color: C.background1, paraSpaceAfter: 3 });
  T(s, 'Free stock photos from Unsplash, Pexels and the Ageing Better image library will do to start. Replace them with your own from the taster day.', { x: 6.25, y: 4.05, w: 3.1, h: 0.8, fontSize: 11, color: C.accent2 });

  // 11 Budget
  pres.addSection({ title: 'Budget and measures' });
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Budget and measures' });
  s.addText('The whole marketing plan costs about £140', { placeholder: 'title' });
  const bud = [['250 A5 flyers','£25'],['20 A3 posters','£20'],['A vinyl banner for the hall','£40'],['Tea and biscuits for the taster day','£15'],['Bring-a-friend prizes, such as a new paddle','£10'],['Facebook ads (only if needed)','£30']];
  const hdr = (t,al)=>({ text: t, options: { bold: true, color: C.background1, fill: { color: C.accent1 }, align: al||'left' } });
  s.addTable([[hdr('Item'),hdr('Estimate','right')], ...bud.map(r=>[{ text: r[0] },{ text: r[1], options: { align: 'right' } }]), [{ text: 'Total', options: { bold: true } },{ text: '£140', options: { bold: true, align: 'right' } }]],
    { x: 0.5, y: 1.3, w: 5.4, colW: [4.2,1.2], fontSize: 14, color: C.text1, border: { type: 'solid', pt: 0.75, color: HEX.lt2 }, rowH: 0.42, objectName: 'Budget table' });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.3, y: 1.3, w: 3.2, h: 3.6, rectRadius: 0.15, fill: { color: C.accent2 }, line: { type: 'none' }, objectName: 'Budget callout' });
  T(s, '7', { x: 6.55, y: 1.5, w: 2.8, h: 1.1, fontSize: 66, bold: true, fontFace: THEME.headFontFace });
  T(s, 'sessions with 16 players at £7 would pay for the marketing, once the hall is covered.', { x: 6.55, y: 2.7, w: 2.8, h: 1.0, fontSize: 15 });
  T(s, 'Everything else, such as Facebook, partners and word of mouth, is free. It only costs time.', { x: 6.55, y: 3.75, w: 2.8, h: 1.0, fontSize: 13, color: C.text2 });
  T(s, 'All figures are estimates. Get print quotes locally or online.', { x: 0.5, y: 4.95, w: 5, h: 0.25, fontSize: 10, color: C.accent5 });
  s.addNotes('At an estimated £22 surplus a session, £140 of marketing is covered after about 7 sessions. That assumes a hall at £45 an hour for 2 hours.');

  // 12 Measures
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Budget and measures' });
  s.addText('Six numbers to check every month', { placeholder: 'title' });
  const kpi = [['60','people on the interest list','by 30 April'],['30','people at taster sessions','May and June'],['50%','of taster players becoming regulars','by July'],['13+','players a session, enough to cover the hall','from July'],['16','regular players','by 31 August'],['75%','still playing after 8 weeks','from September']];
  kpi.forEach((k,i)=>{ const col=i%3,row=Math.floor(i/3), x=0.5+col*3.05, y=1.3+row*1.85;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.85, h: 1.65, rectRadius: 0.12, fill: { color: i===4?C.accent1:C.background2 }, line: { type: 'none' }, objectName: 'KPI card '+(i+1) });
    T(s, k[0], { x: x+0.2, y: y+0.15, w: 2.5, h: 0.7, fontSize: 34, bold: true, fontFace: THEME.headFontFace, color: i===4?C.accent2:C.accent1 });
    T(s, k[1], { x: x+0.2, y: y+0.78, w: 2.5, h: 0.45, fontSize: 13, color: i===4?C.background1:C.text1 });
    T(s, k[2], { x: x+0.2, y: y+1.3, w: 2.5, h: 0.3, fontSize: 11, bold: true, color: i===4?C.background2:C.accent5 });
  });
  s.addNotes('Track these in a simple spreadsheet. The "how did you hear about us" answers show which channels are working.');

  // 13 Next 30 days
  pres.addSection({ title: 'Next steps' });
  s = pres.addSlide({ masterName: 'CONTENT_DARK', sectionTitle: 'Next steps' });
  s.addText('The next 30 days', { placeholder: 'title' });
  const todo = ['Ask 2 or 3 friends to help run it','Set up an email address and a Facebook page','Join Pickleball England as a club and set up insurance','Email Hele\'s and Plympton Academy for prices and free slots','Ask the existing club about its waiting list','Contact Plymouth U3A and Age UK Plymouth','Choose 6 stock photos from the shot list','Order the first 250 flyers'];
  for (let i=0;i<8;i++){ const col=Math.floor(i/4), row=i%4, x=0.5+col*4.6, y=1.3+row*0.9;
    await iconCircle(s, 'FaCheck', x, y, 0.5, C.accent2, HEX.dk2, 'Step '+(i+1));
    T(s, todo[i], { x: x+0.7, y, w: 3.7, h: 0.5, fontSize: 15, color: C.background1, valign: 'middle' });
  }

  await pres.writeFile({ fileName: '/home/user/trial-nathan/pickleball/deck/Plympton-Pickleball-Marketing-Strategy.pptx' });
  await applyTheme('/home/user/trial-nathan/pickleball/deck/Plympton-Pickleball-Marketing-Strategy.pptx', THEME);
  console.log('done');
})();
