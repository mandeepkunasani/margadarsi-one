/** Leadership and contact details shown on the public school website. */
export const SCHOOL_NAME = 'Margadarsi High School'
export const SCHOOL_PHONE = '08672-232323'

export type Contact = { role: string; name: string; phone: string; email: string; photo?: string }

export const LEADERSHIP: Contact[] = [
  { role: 'Chairman & Founder', name: 'K.V. Suguna Kumar', phone: '9849973724', email: 'margadarsisugun@gmail.com', photo: '/chairman-founder.jpg' },
  { role: 'Director', name: 'K.L.S. Charan', phone: '8919582608', email: 'lakshmisaicharankunasani@gmail.com' },
  { role: 'Director', name: 'K. Shilpa', phone: '+91 89040 47768', email: 'kunasanishipla@gmail.com' },
]

/** tel: link for a phone number as written on the page. */
export const telHref = (phone: string) => 'tel:' + phone.replace(/[^\d+]/g, '')
