/* 동물 진화 2048 — 12마리 동물 얼굴 (오리지널 인라인 SVG)
 * 외부 이미지 없이 파일 안에서만 그린다. viewBox 0 0 100 100.
 */
(function (global) {
  'use strict';

  function eye(cx, cy, rx, ry) {
    return '<ellipse cx="' + cx + '" cy="' + cy + '" rx="' + rx + '" ry="' + ry + '" fill="#3A2A28"/>' +
      '<circle cx="' + (cx - 1.8) + '" cy="' + (cy - 2.2) + '" r="1.9" fill="#fff"/>' +
      '<circle cx="' + (cx + 1.4) + '" cy="' + (cy + 2.2) + '" r="1" fill="#fff" opacity=".75"/>';
  }

  function eyes(cy, rx, ry) {
    rx = rx || 5.2; ry = ry || 6.2;
    return eye(38.5, cy, rx, ry) + eye(61.5, cy, rx, ry);
  }

  var ART = {
    2: {
      name: '병아리',
      c1: '#FFF7CE', c2: '#FFE07A', c3: '#E4B538',
      art:
        '<ellipse cx="50" cy="57" rx="31" ry="28" fill="#FFDC62"/>' +
        '<ellipse cx="50" cy="51" rx="26" ry="20" fill="#FFEA9E" opacity=".55"/>' +
        '<path d="M45 30q-3-11 3-14 0 9 5 12" fill="none" stroke="#EEB62C" stroke-width="3.4" stroke-linecap="round"/>' +
        '<path d="M54 29q5-8 10-7" fill="none" stroke="#EEB62C" stroke-width="3" stroke-linecap="round"/>' +
        '<ellipse cx="21" cy="69" rx="6.5" ry="9" fill="#F8C93F" transform="rotate(-16 21 69)"/>' +
        '<ellipse cx="79" cy="69" rx="6.5" ry="9" fill="#F8C93F" transform="rotate(16 79 69)"/>' +
        eyes(52, 5.6, 6.8) +
        '<path d="M43.4 59.6q6.6-3.2 13.2 0-6.6 9.6-13.2 0z" fill="#FF9E3D"/>' +
        '<ellipse cx="30" cy="62" rx="6" ry="3.6" fill="#FF9EB0" opacity=".5"/>' +
        '<ellipse cx="70" cy="62" rx="6" ry="3.6" fill="#FF9EB0" opacity=".5"/>'
    },
    4: {
      name: '토끼',
      c1: '#FFEFF5', c2: '#FFD3E2', c3: '#E3A4BB',
      art:
        '<ellipse cx="37" cy="26" rx="8.5" ry="17.5" fill="#FFFAFD" stroke="#EFD2DF" stroke-width="1.6" transform="rotate(-11 37 26)"/>' +
        '<ellipse cx="37" cy="27" rx="4.3" ry="12" fill="#FFC6D8" transform="rotate(-11 37 27)"/>' +
        '<ellipse cx="63" cy="26" rx="8.5" ry="17.5" fill="#FFFAFD" stroke="#EFD2DF" stroke-width="1.6" transform="rotate(11 63 26)"/>' +
        '<ellipse cx="63" cy="27" rx="4.3" ry="12" fill="#FFC6D8" transform="rotate(11 63 27)"/>' +
        '<ellipse cx="50" cy="61" rx="27.5" ry="24.5" fill="#FFFAFD" stroke="#EFD2DF" stroke-width="1.6"/>' +
        eyes(57) +
        '<path d="M46.6 65.8q3.4-2.4 6.8 0-3.4 4-6.8 0z" fill="#FF9DB6"/>' +
        '<path d="M50 69.2v2.4" fill="none" stroke="#C98CA0" stroke-width="1.7" stroke-linecap="round"/>' +
        '<rect x="46.6" y="71.6" width="6.8" height="5" rx="2" fill="#fff" stroke="#EFD6E0" stroke-width="1.2"/>' +
        '<path d="M50 71.8v4.6" stroke="#EFD6E0" stroke-width="1"/>' +
        '<ellipse cx="30" cy="66" rx="6" ry="3.6" fill="#FFA6BC" opacity=".5"/>' +
        '<ellipse cx="70" cy="66" rx="6" ry="3.6" fill="#FFA6BC" opacity=".5"/>'
    },
    8: {
      name: '아기 고양이',
      short: '고양이',
      c1: '#FFF1DE', c2: '#FFD9A8', c3: '#E2AE74',
      art:
        '<path d="M30 36 24 10l23 17z" fill="#FFD7A3" stroke="#EDB87F" stroke-width="1.6" stroke-linejoin="round"/>' +
        '<path d="M31.5 31 28.5 16l12.5 7.5z" fill="#FFC1C9"/>' +
        '<path d="M70 36 76 10 53 27z" fill="#FFD7A3" stroke="#EDB87F" stroke-width="1.6" stroke-linejoin="round"/>' +
        '<path d="M68.5 31 71.5 16 59 23.5z" fill="#FFC1C9"/>' +
        '<ellipse cx="50" cy="57" rx="28.5" ry="26.5" fill="#FFD7A3"/>' +
        eyes(56, 5.4, 6.4) +
        '<path d="M46 64q4-2.8 8 0-4 4.6-8 0z" fill="#FF9DB6"/>' +
        '<path d="M50 68v2.6M50 70.6q-4 3.4-7 .6M50 70.6q4 3.4 7 .6" fill="none" stroke="#C98CA0" stroke-width="1.7" stroke-linecap="round"/>' +
        '<path d="M30 64H19M30 69l-10 2.6M70 64h11M70 69l10 2.6" stroke="#E6A45E" stroke-width="1.4" stroke-linecap="round" opacity=".85"/>' +
        '<ellipse cx="30" cy="66" rx="6" ry="3.6" fill="#FFA6BC" opacity=".5"/>' +
        '<ellipse cx="70" cy="66" rx="6" ry="3.6" fill="#FFA6BC" opacity=".5"/>'
    },
    16: {
      name: '강아지',
      c1: '#FBF1E1', c2: '#F0D5B0', c3: '#C69A6A',
      art:
        '<ellipse cx="22" cy="53" rx="9.5" ry="19" fill="#C8996A" transform="rotate(14 22 53)"/>' +
        '<ellipse cx="78" cy="53" rx="9.5" ry="19" fill="#C8996A" transform="rotate(-14 78 53)"/>' +
        '<circle cx="50" cy="55" r="27" fill="#F8E6CC"/>' +
        '<ellipse cx="39" cy="50" rx="10.5" ry="11.5" fill="#E2BE96" opacity=".9"/>' +
        eyes(51) +
        '<path d="M33 41q4-3 7.5-.4M59.5 40.6q3.5-2.6 7.5.4" fill="none" stroke="#C8996A" stroke-width="2" stroke-linecap="round" opacity=".75"/>' +
        '<ellipse cx="50" cy="62" rx="5.6" ry="4.3" fill="#59413A"/>' +
        '<circle cx="48.3" cy="60.6" r="1.4" fill="#fff" opacity=".55"/>' +
        '<path d="M50 66.2v3.2M50 69.4q-4 3.4-7 .6M50 69.4q4 3.4 7 .6" fill="none" stroke="#59413A" stroke-width="1.8" stroke-linecap="round"/>' +
        '<path d="M46.3 71.4q3.7 9.2 7.4 0-3.7 2.6-7.4 0z" fill="#FF9DB6" stroke="#E48BA3" stroke-width="1"/>' +
        '<path d="M50 72v5.6" stroke="#E48BA3" stroke-width="1" opacity=".8"/>' +
        '<ellipse cx="29" cy="64" rx="5.6" ry="3.4" fill="#FFA6BC" opacity=".4"/>' +
        '<ellipse cx="71" cy="64" rx="5.6" ry="3.4" fill="#FFA6BC" opacity=".4"/>'
    },
    32: {
      name: '여우',
      c1: '#FFE8D6', c2: '#FFB47E', c3: '#DD8049',
      art:
        '<path d="M26 36 20 9l26 17z" fill="#FF8E4F" stroke="#EF7538" stroke-width="1.4" stroke-linejoin="round"/>' +
        '<path d="M27.5 31 24.5 15 40 26z" fill="#FFD9C6"/>' +
        '<path d="M74 36 80 9 54 26z" fill="#FF8E4F" stroke="#EF7538" stroke-width="1.4" stroke-linejoin="round"/>' +
        '<path d="M72.5 31 75.5 15 60 26z" fill="#FFD9C6"/>' +
        '<circle cx="50" cy="55" r="27" fill="#FF9C5E"/>' +
        '<ellipse cx="50" cy="66" rx="15" ry="10.5" fill="#FFF4EA"/>' +
        '<ellipse cx="32" cy="66" rx="7" ry="5.4" fill="#FFF4EA" opacity=".9" transform="rotate(-12 32 66)"/>' +
        '<ellipse cx="68" cy="66" rx="7" ry="5.4" fill="#FFF4EA" opacity=".9" transform="rotate(12 68 66)"/>' +
        eyes(51) +
        '<path d="M45.6 61.6q4.4-3 8.8 0-4.4 5.4-8.8 0z" fill="#4A3530"/>' +
        '<path d="M50 66.6v2.6M50 69.2q-3.6 3.2-6.2 .8M50 69.2q3.6 3.2 6.2 .8" fill="none" stroke="#9A715C" stroke-width="1.7" stroke-linecap="round"/>' +
        '<ellipse cx="28" cy="59" rx="5.4" ry="3.2" fill="#FF8FA8" opacity=".35"/>' +
        '<ellipse cx="72" cy="59" rx="5.4" ry="3.2" fill="#FF8FA8" opacity=".35"/>'
    },
    64: {
      name: '팬더',
      c1: '#F7F8FB', c2: '#E4E7EE', c3: '#B7BECC',
      art:
        '<circle cx="26" cy="31" r="11.5" fill="#3A3A44"/>' +
        '<circle cx="74" cy="31" r="11.5" fill="#3A3A44"/>' +
        '<circle cx="50" cy="56" r="27" fill="#FFFCF7"/>' +
        '<ellipse cx="38.5" cy="52" rx="9.4" ry="11" fill="#3A3A44" transform="rotate(-16 38.5 52)"/>' +
        '<ellipse cx="61.5" cy="52" rx="9.4" ry="11" fill="#3A3A44" transform="rotate(16 61.5 52)"/>' +
        '<circle cx="39" cy="51.5" r="3.6" fill="#fff"/>' +
        '<circle cx="39.4" cy="52" r="2.1" fill="#2A2A32"/>' +
        '<circle cx="38.3" cy="50.6" r=".9" fill="#fff"/>' +
        '<circle cx="61" cy="51.5" r="3.6" fill="#fff"/>' +
        '<circle cx="60.6" cy="52" r="2.1" fill="#2A2A32"/>' +
        '<circle cx="61.7" cy="50.6" r=".9" fill="#fff"/>' +
        '<ellipse cx="50" cy="65" rx="5" ry="3.6" fill="#3A3A44"/>' +
        '<path d="M50 68.6v2M50 70.6q-3.4 2.8-6 .4M50 70.6q3.4 2.8 6 .4" fill="none" stroke="#3A3A44" stroke-width="1.7" stroke-linecap="round"/>' +
        '<ellipse cx="27" cy="66" rx="5.4" ry="3.2" fill="#FFA6BC" opacity=".35"/>' +
        '<ellipse cx="73" cy="66" rx="5.4" ry="3.2" fill="#FFA6BC" opacity=".35"/>'
    },
    128: {
      name: '코알라',
      c1: '#EDF3F5', c2: '#D3E0E5', c3: '#A3B8C0',
      art:
        '<circle cx="19" cy="40" r="15.5" fill="#C6D1D6"/>' +
        '<circle cx="9" cy="33" r="4" fill="#D7E0E4"/><circle cx="8" cy="45" r="3.4" fill="#D7E0E4"/><circle cx="12" cy="54" r="3" fill="#D7E0E4"/>' +
        '<circle cx="19" cy="40" r="8.6" fill="#EFDCE1"/>' +
        '<circle cx="81" cy="40" r="15.5" fill="#C6D1D6"/>' +
        '<circle cx="91" cy="33" r="4" fill="#D7E0E4"/><circle cx="92" cy="45" r="3.4" fill="#D7E0E4"/><circle cx="88" cy="54" r="3" fill="#D7E0E4"/>' +
        '<circle cx="81" cy="40" r="8.6" fill="#EFDCE1"/>' +
        '<ellipse cx="50" cy="56" rx="26" ry="24" fill="#CFD9DE"/>' +
        '<ellipse cx="38" cy="52" rx="4.4" ry="5.2" fill="#3A2A28"/>' +
        '<circle cx="36.6" cy="50.2" r="1.6" fill="#fff"/>' +
        '<ellipse cx="62" cy="52" rx="4.4" ry="5.2" fill="#3A2A28"/>' +
        '<circle cx="60.6" cy="50.2" r="1.6" fill="#fff"/>' +
        '<ellipse cx="50" cy="63" rx="11" ry="8.6" fill="#6E7B83"/>' +
        '<ellipse cx="46" cy="60.4" rx="3.4" ry="2.2" fill="#fff" opacity=".3"/>' +
        '<path d="M45.5 73.6q4.5 3.2 9 0" fill="none" stroke="#7A858B" stroke-width="1.8" stroke-linecap="round"/>' +
        '<ellipse cx="27" cy="64" rx="5.4" ry="3.2" fill="#FFA6BC" opacity=".32"/>' +
        '<ellipse cx="73" cy="64" rx="5.4" ry="3.2" fill="#FFA6BC" opacity=".32"/>'
    },
    256: {
      name: '사자',
      c1: '#FFF3D6', c2: '#FFD77A', c3: '#DDAE3C',
      art:
        '<g fill="#F2A344">' +
        '<circle cx="79" cy="55" r="10.5"/><circle cx="75.1" cy="69.5" r="10.5"/>' +
        '<circle cx="64.5" cy="80.1" r="10.5"/><circle cx="50" cy="84" r="10.5"/>' +
        '<circle cx="35.5" cy="80.1" r="10.5"/><circle cx="24.9" cy="69.5" r="10.5"/>' +
        '<circle cx="21" cy="55" r="10.5"/><circle cx="24.9" cy="40.5" r="10.5"/>' +
        '<circle cx="35.5" cy="29.9" r="10.5"/><circle cx="50" cy="26" r="10.5"/>' +
        '<circle cx="64.5" cy="29.9" r="10.5"/><circle cx="75.1" cy="40.5" r="10.5"/>' +
        '</g>' +
        '<circle cx="31" cy="37" r="7" fill="#E9973B"/>' +
        '<circle cx="69" cy="37" r="7" fill="#E9973B"/>' +
        '<circle cx="50" cy="55" r="24.5" fill="#FFDA8C"/>' +
        '<ellipse cx="50" cy="64" rx="13.5" ry="10" fill="#FFF1D2"/>' +
        eyes(50) +
        '<path d="M45 59.6q5-3 10 0-5 6-10 0z" fill="#8A5A38"/>' +
        '<path d="M50 65.2v2.4M50 67.6q-3.4 3-6 .6M50 67.6q3.4 3 6 .6" fill="none" stroke="#B07B4F" stroke-width="1.7" stroke-linecap="round"/>' +
        '<path d="M34 62l-8-1.6M34 67l-8 1.8M66 62l8-1.6M66 67l8 1.8" stroke="#E2A94E" stroke-width="1.5" stroke-linecap="round" opacity=".9"/>'
    },
    512: {
      name: '코끼리',
      c1: '#EEF1FC', c2: '#D2D6F3', c3: '#A6ACD6',
      art:
        '<ellipse cx="19" cy="42" rx="17" ry="21.5" fill="#AEC8E4" stroke="#98B6D8" stroke-width="1.4" transform="rotate(-10 19 42)"/>' +
        '<ellipse cx="21" cy="44" rx="10" ry="13.5" fill="#F2D9E2"/>' +
        '<ellipse cx="81" cy="42" rx="17" ry="21.5" fill="#AEC8E4" stroke="#98B6D8" stroke-width="1.4" transform="rotate(10 81 42)"/>' +
        '<ellipse cx="79" cy="44" rx="10" ry="13.5" fill="#F2D9E2"/>' +
        '<circle cx="50" cy="50" r="23.5" fill="#C7D9EE"/>' +
        '<path d="M38 62q-4 5-1 9" fill="none" stroke="#FFFBF0" stroke-width="4.6" stroke-linecap="round"/>' +
        '<path d="M62 62q4 5 1 9" fill="none" stroke="#FFFBF0" stroke-width="4.6" stroke-linecap="round"/>' +
        '<path d="M46 56q-3 16 0 23 2 7 10 8 8 0 9-8 1-6-5-8" fill="none" stroke="#A8C2DE" stroke-width="15" stroke-linecap="round"/>' +
        '<path d="M46 56q-3 16 0 23 2 7 10 8 8 0 9-8 1-6-5-8" fill="none" stroke="#CFE0F0" stroke-width="11" stroke-linecap="round"/>' +
        '<ellipse cx="39" cy="47" rx="4.8" ry="5.8" fill="#3A2A28"/>' +
        '<circle cx="37.4" cy="45" r="1.8" fill="#fff"/>' +
        '<ellipse cx="61" cy="47" rx="4.8" ry="5.8" fill="#3A2A28"/>' +
        '<circle cx="59.4" cy="45" r="1.8" fill="#fff"/>' +
        '<ellipse cx="27" cy="58" rx="5.4" ry="3.2" fill="#FFA6BC" opacity=".4"/>' +
        '<ellipse cx="73" cy="58" rx="5.4" ry="3.2" fill="#FFA6BC" opacity=".4"/>'
    },
    1024: {
      name: '고래',
      c1: '#E7F5FF', c2: '#B7DFF8', c3: '#7EB2D2',
      art:
        '<path d="M50 33q-10-14-2-22" fill="none" stroke="#BFE7FF" stroke-width="4.6" stroke-linecap="round"/>' +
        '<circle cx="42" cy="14" r="3.2" fill="#DDF3FF"/>' +
        '<circle cx="58" cy="14.5" r="2.8" fill="#DDF3FF"/>' +
        '<circle cx="50" cy="7.5" r="3.4" fill="#EAF8FF"/>' +
        '<path d="M16 58q0-27 34-27t34 27q0 24-34 24T16 58z" fill="#8AC8F0"/>' +
        '<path d="M22 60q7 19 28 19t28-19q-28 9-56 0z" fill="#DCF0FF"/>' +
        '<path d="M18 64q-9 4-3 11 5-3 7-8z" fill="#6FB2DE"/>' +
        '<ellipse cx="37" cy="53" rx="5.4" ry="6.4" fill="#2F5F7E"/>' +
        '<circle cx="35.2" cy="50.8" r="1.9" fill="#fff"/>' +
        '<path d="M31 45.6q3.4-2.6 6.4-.6" fill="none" stroke="#2F5F7E" stroke-width="2" stroke-linecap="round"/>' +
        '<ellipse cx="63" cy="53" rx="5.4" ry="6.4" fill="#2F5F7E"/>' +
        '<circle cx="61.2" cy="50.8" r="1.9" fill="#fff"/>' +
        '<path d="M69 45.6q-3.4-2.6-6.4-.6" fill="none" stroke="#2F5F7E" stroke-width="2" stroke-linecap="round"/>' +
        '<path d="M47 64q5 5.4 11 0" fill="none" stroke="#2F5F7E" stroke-width="2.2" stroke-linecap="round"/>' +
        '<ellipse cx="29" cy="61" rx="5.4" ry="3.2" fill="#FFA6BC" opacity=".45"/>' +
        '<ellipse cx="71" cy="61" rx="5.4" ry="3.2" fill="#FFA6BC" opacity=".45"/>'
    },
    2048: {
      name: '유니콘',
      c1: '#FBF1FF', c2: '#E7C9FB', c3: '#B98BD6',
      art:
        '<path d="M36 36q-20-4-24 12t8 28q7 9 16 11-9-13-7-26 2-11 9-17z" fill="#FFC9DE"/>' +
        '<path d="M38 45q-16 2-18 16t7 21q5 5 11 6-7-11-6-21 1-10 8-16z" fill="#CBE9FF"/>' +
        '<path d="M64 36q20-4 24 12t-8 28q-7 9-16 11 9-13 7-26-2-11-9-17z" fill="#D9CBFF"/>' +
        '<path d="M62 45q16 2 18 16t-7 21q-5 5-11 6 7-11 6-21-1-10-8-16z" fill="#FFE3B2"/>' +
        '<path d="M36 40l-4-13 12 8z" fill="#FFFAFE" stroke="#F1D9E8" stroke-width="1.2" stroke-linejoin="round"/>' +
        '<path d="M34.6 35l-1.4-6 5 3.4z" fill="#FFD3E4"/>' +
        '<path d="M64 40l4-13-12 8z" fill="#FFFAFE" stroke="#F1D9E8" stroke-width="1.2" stroke-linejoin="round"/>' +
        '<path d="M65.4 35l1.4-6-5 3.4z" fill="#FFD3E4"/>' +
        '<path d="M50 7 40.5 34q9.5 5 19 0z" fill="#FFD36E" stroke="#E9B03F" stroke-width="1.3"/>' +
        '<path d="M44.6 29q5.4 2.4 10.8 0M46.6 22q3.4 1.8 6.8 0M48.4 15q1.6 1 3.2 0" fill="none" stroke="#E9B03F" stroke-width="1.5" stroke-linecap="round"/>' +
        '<ellipse cx="50" cy="59" rx="25.5" ry="24" fill="#FFFBFE" stroke="#F1D9E8" stroke-width="1.2"/>' +
        '<path d="M38 39q8-10 17-5-7 2-7 9z" fill="#FFC9DE"/>' +
        '<ellipse cx="41" cy="59" rx="5.2" ry="6.2" fill="#3B2A35"/>' +
        '<circle cx="39.2" cy="56.6" r="1.9" fill="#fff"/>' +
        '<circle cx="42.4" cy="61.4" r="1" fill="#fff" opacity=".8"/>' +
        '<ellipse cx="59" cy="59" rx="5.2" ry="6.2" fill="#3B2A35"/>' +
        '<circle cx="57.2" cy="56.6" r="1.9" fill="#fff"/>' +
        '<circle cx="60.4" cy="61.4" r="1" fill="#fff" opacity=".8"/>' +
        '<ellipse cx="47.4" cy="68.6" rx="1.6" ry="1.1" fill="#D9B7C8"/>' +
        '<ellipse cx="52.6" cy="68.6" rx="1.6" ry="1.1" fill="#D9B7C8"/>' +
        '<path d="M50 71.2q-3 3-5 .4M50 71.2q3 3 5 .4" fill="none" stroke="#D9A8BD" stroke-width="1.6" stroke-linecap="round"/>' +
        '<ellipse cx="31" cy="65" rx="5.4" ry="3.2" fill="#FFA6C4" opacity=".45"/>' +
        '<ellipse cx="69" cy="65" rx="5.4" ry="3.2" fill="#FFA6C4" opacity=".45"/>' +
        '<path d="M20 24l1.4 3.6L25 29l-3.6 1.4L20 34l-1.4-3.6L15 29l3.6-1.4z" fill="#FFF3B8"/>' +
        '<path d="M82 30l1 2.6 2.6 1-2.6 1-1 2.6-1-2.6-2.6-1 2.6-1z" fill="#FFF3B8"/>'
    },
    4096: {
      name: '황금 용',
      c1: '#FFFBEC', c2: '#FFE187', c3: '#DDAE2B',
      art:
        '<path d="M37 27q-10-9-5-18 7 10 12 11z" fill="#E8A93B" stroke="#D3962E" stroke-width="1"/>' +
        '<path d="M63 27q10-9 5-18-7 10-12 11z" fill="#E8A93B" stroke="#D3962E" stroke-width="1"/>' +
        '<path d="M40 35l4-10 4 10zM50 33l4-12 4 12zM60 35l4-10 4 10z" fill="#E8A93B" stroke="#D3962E" stroke-width=".8"/>' +
        '<ellipse cx="50" cy="57" rx="27" ry="25" fill="#FFC94A"/>' +
        '<path d="M37 43q6-4 12-1M63 43q-6-4-12-1" fill="none" stroke="#E8A93B" stroke-width="3" stroke-linecap="round"/>' +
        '<path d="M43 47q7-3 14 0" fill="none" stroke="#EFC25A" stroke-width="2.4" stroke-linecap="round"/>' +
        '<ellipse cx="39.5" cy="53" rx="5" ry="6" fill="#4A3418"/>' +
        '<circle cx="37.7" cy="50.7" r="1.9" fill="#fff"/>' +
        '<circle cx="40.8" cy="54.4" r="1.3" fill="#FFE9A8"/>' +
        '<ellipse cx="60.5" cy="53" rx="5" ry="6" fill="#4A3418"/>' +
        '<circle cx="58.7" cy="50.7" r="1.9" fill="#fff"/>' +
        '<circle cx="61.8" cy="54.4" r="1.3" fill="#FFE9A8"/>' +
        '<ellipse cx="50" cy="68" rx="13.5" ry="9" fill="#FFE7A8"/>' +
        '<circle cx="46.2" cy="65.6" r="1.5" fill="#C58F2E"/>' +
        '<circle cx="53.8" cy="65.6" r="1.5" fill="#C58F2E"/>' +
        '<path d="M43.2 72.8l1.4 6.4 3.8-5.2zM56.8 72.8l-1.4 6.4-3.8-5.2z" fill="#FFFDF6"/>' +
        '<path d="M37 62q-13-2-17-9M37 68q-14 1-18-4M63 62q13-2 17-9M63 68q14 1 18-4" fill="none" stroke="#E8A93B" stroke-width="2" stroke-linecap="round" opacity=".95"/>' +
        '<path d="M29 55q3 3 6 0M65 55q3 3 6 0" fill="none" stroke="#E9B33F" stroke-width="1.6" stroke-linecap="round" opacity=".8"/>' +
        '<ellipse cx="29" cy="66" rx="5" ry="3" fill="#FF9EB0" opacity=".3"/>' +
        '<ellipse cx="71" cy="66" rx="5" ry="3" fill="#FF9EB0" opacity=".3"/>' +
        '<path d="M16 31l1.5 4 4 1.5-4 1.5-1.5 4-1.5-4-4-1.5 4-1.5z" fill="#FFF6C9"/>' +
        '<path d="M84 38l1 2.6 2.6 1-2.6 1-1 2.6-1-2.6-2.6-1 2.6-1z" fill="#FFF6C9"/>' +
        '<circle cx="79" cy="18" r="1.6" fill="#FFF6C9"/>' +
        '<circle cx="21" cy="14" r="1.3" fill="#FFF6C9"/>'
    }
  };

  var ORDER = [2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096];

  function face(value) {
    var a = ART[value];
    if (!a) return '';
    return '<svg class="animal" viewBox="0 0 100 100" role="img" aria-label="' + a.name + '">' + a.art + '</svg>';
  }

  function name(value) {
    return ART[value] ? ART[value].name : '';
  }

  global.AnimalArt = {
    ART: ART,
    ORDER: ORDER,
    face: face,
    name: name
  };
})(typeof window !== 'undefined' ? window : globalThis);
