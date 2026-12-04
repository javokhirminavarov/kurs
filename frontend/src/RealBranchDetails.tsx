import { Clock3, MapPin, Phone, Navigation } from 'lucide-react';
import { BankLogo } from './BankLogo';
import { quoteCondition } from './data/presentation';
import { publishedHours } from './data/branchHours';
import { directionsLink, phoneLink } from './data/branchMap';
import { formatDecimal } from './data/decimal';
import type { BranchRecord, Offer, Direction } from './data/types';

export default function RealBranchDetails({ branch, offer, currency, direction, onDirections }: { onDirections?: () => void; branch: BranchRecord; offer?: Offer; currency: string; direction: Direction }) {
  const directions = directionsLink(branch), phone = phoneLink(branch.phone), hours = publishedHours(branch.ordinary_weekly_hours);
  return <><div className="detail-bank"><BankLogo bankId={branch.bank_id} name={branch.bank_name} size="detail"/><div><h3>{branch.bank_name}</h3><p>{branch.name}</p></div></div>
    <p className="delivery-note">{branch.fx_service_evidence.published === true ? 'Bank manbasida ayirboshlash xizmati ko‘rsatilgan.' : 'Bu ofisda ayirboshlash xizmati tasdiqlanmagan.'}</p>
    <div className="branch-rate"><span>Bank e’lon qilgan kurs · {direction === 'sell' ? 'Sotaman' : 'Sotib olaman'}</span><strong>{offer ? `1 ${currency} = ${formatDecimal(offer.rate)} so‘m` : `${currency} uchun mos bank kursi mavjud emas`}</strong>{offer && <><p>Bank kursi. Filialda farq qilishi mumkin.</p>{quoteCondition(offer.conditions) && <p>{quoteCondition(offer.conditions)}</p>}<a href={offer.source_url} target="_blank" rel="noreferrer">Kurs manbasi</a></>}</div>
    <dl className="branch-facts"><div><dt><MapPin size={18}/>Manzil</dt><dd>{branch.address}<br/>{branch.city_id || 'Shahar noma’lum'}{!directions && <><br/>Xaritadagi joylashuv mavjud emas</>}</dd></div><div><dt><Clock3 size={18}/>E’lon qilingan ish vaqti</dt><dd>{hours || 'Ish vaqti noma’lum'}<br/>Bayram jadvali va hozir ochiqligi noma’lum.</dd></div><div><dt><Phone size={18}/>Telefon</dt><dd>{branch.phone || 'Telefon noma’lum'}</dd></div></dl>
    <div className="branch-actions">{directions && <a className="primary-button" href={directions} onClick={onDirections} target="_blank" rel="noreferrer"><Navigation size={18}/>Yo‘lni ko‘rish</a>}{phone && <a className="secondary-button" href={phone}><Phone size={18}/>Qo‘ng‘iroq qilish</a>}</div>
    <div className="source-info"><p>Manba tekshirilgan: {new Intl.DateTimeFormat('uz-UZ', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Tashkent' }).format(new Date(branch.provenance.retrieved_at))} (Toshkent). Ma’lumot haftalik yangilanadi.</p><a href={branch.provenance.source_url} target="_blank" rel="noreferrer">Filialning rasmiy manbasi</a></div></>;
}
