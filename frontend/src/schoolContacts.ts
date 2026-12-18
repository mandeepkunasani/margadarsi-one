/** Leadership and contact details shown on the public school website. */
export const SCHOOL_NAME = 'Margadarsi High School'
export const SCHOOL_PHONE = '08672-232323'

export type Contact = { role: string; name: string; phone: string; email: string; photo?: string }

export const LEADERSHIP: Contact[] = [
  { role: 'Chairman & Founder', name: 'K.V. Suguna Kumar', phone: '9849973724', email: 'margadarsisugun@gmail.com', photo: '/chairman-founder.jpg' },
  { role: 'Director', name: 'K.L.S. Charan', phone: '8919582608', email: 'lakshmisaicharankunasani@gmail.com', photo: '/director-charan.jpg' },
  { role: 'Administrator', name: 'K. Mandeep', phone: '9573462444', email: 'mandeepkunasani@gmail.com', photo: '/administrator-mandeep.jpg' },
]

/** tel: link for a phone number as written on the page. */
export const telHref = (phone: string) => 'tel:' + phone.replace(/[^\d+]/g, '')

export type Message = { key: string; title: string; from: string; role: string; photo?: string; text: string }

/** Welcome messages shown on the website. Edit the wording here or set the Headmaster's and Founder's text in School profile. */
export const MESSAGES: Message[] = [
  {
    key: 'chairman', title: 'From our Chairman & Founder', from: 'K.V. Suguna Kumar', role: 'Chairman & Founder', photo: '/chairman-founder.jpg',
    text: 'Margadarsi High School was started with one hope: that every child in Bantumilli and the villages around it can learn well close to home. We want our students to grow up confident, kind and curious, with strong roots in Telugu and the skills the world asks for today, from science and computers to coding. Thank you to every parent who trusts us with their child.',
  },
  {
    key: 'directors', title: 'From our Director', from: 'K.L.S. Charan', role: 'Director', photo: '/director-charan.jpg',
    text: 'We want Margadarsi to be a school where learning and safety go hand in hand. Buses reach the villages around Bantumilli with a driver and an attendant on board, and parents can track their child’s bus live. Our school app keeps families close to everyday school life. We are always glad to hear from parents about how we can do better.',
  },
  {
    key: 'headmaster', title: 'From our Headmaster', from: 'Rajababu', role: 'Headmaster',
    text: 'Every school day at Margadarsi begins together at morning assembly. From there, our teachers give each class a planned timetable, regular unit tests and steady attention, so no child is left behind. Classes 9 and 10 stay for extra study each evening as they prepare for their board exams. I invite parents to follow their child’s homework, marks and bus in our school app, and to speak with us any time.',
  },
]
