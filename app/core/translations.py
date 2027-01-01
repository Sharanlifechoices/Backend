"""Chinese (Singapore, simplified), Japanese and Spanish (Latin American) wording for emails and the download and
unsubscribe pages. Key = the exact English in the code. Same word list as the website (Frontend docs/translation-glossary.md).
"""

TEXTS: dict[str, dict[str, str]] = {
    "**Your copies are ready -** here are your one-time, non-editable download links. They're yours alone, so save them somewhere safe once you've claimed them:": {
        "zh": "**您的书已准备好 -** 以下是您专属的一次性下载链接（文件不可编辑）。它们只属于您，下载后请妥善保存：",
        "ja": "**ご用意ができました -** あなた専用の一回限りのダウンロードリンクです（ファイルは編集できません）。あなただけのものですので、ダウンロード後は大切に保管してください。",
        "es": "**Tus ejemplares están listos -** aquí tienes tus enlaces de descarga, personales, de un solo uso y no editables. Son solo tuyos, así que guárdalos en un lugar seguro en cuanto los descargues:",
    },
    "**Your copy is ready -** here's your one-time, non-editable download link. It's yours alone, so save it somewhere safe once you've claimed it:": {
        "zh": "**您的书已准备好 -** 以下是您专属的一次性下载链接（文件不可编辑）。它只属于您，下载后请妥善保存：",
        "ja": "**ご用意ができました -** あなた専用の一回限りのダウンロードリンクです（ファイルは編集できません）。あなただけのものですので、ダウンロード後は大切に保管してください。",
        "es": "**Tu ejemplar está listo -** aquí tienes tu enlace de descarga, personal, de un solo uso y no editable. Es solo tuyo, así que guárdalo en un lugar seguro en cuanto lo descargues:",
    },
    "🎂 Happy Birthday, {name} - Your New Year Around the Sun Begins": {
        "zh": "🎂 {name}，生日快乐 - 您环绕太阳的新一年开始了",
        "ja": "🎂 {name}、お誕生日おめでとうございます - 太陽をめぐる新しい一年の始まりです",
        "es": "🎂 Feliz cumpleaños, {name} - Comienza tu nuevo año alrededor del Sol",
    },
    "With gratitude, Sharan Babaji & team": {
        "zh": "Sharan Babaji 与团队 敬上",
        "ja": "感謝をこめて、Sharan Babaji とチーム一同",
        "es": "Con gratitud, Sharan Babaji y su equipo",
    },
    "Your verification code: {code}": {
        "zh": "您的验证码：{code}",
        "ja": "認証コード：{code}",
        "es": "Tu código de verificación: {code}",
    },
    "Welcome to My LifeChoices": {
        "zh": "欢迎来到 My LifeChoices",
        "ja": "My LifeChoices へようこそ",
        "es": "Te damos la bienvenida a My LifeChoices",
    },
    "{title} - course materials (ZIP, 3 books)": {
        "zh": "{title} - 课程资料（ZIP，3 本书）",
        "ja": "{title} - コース教材（ZIP、3冊）",
        "es": "{title} - materiales del curso (ZIP, 3 libros)",
    },
    "Love by Numbers": {
        "zh": "Love by Numbers",
        "ja": "Love by Numbers",
        "es": "Love by Numbers",
    },
    "How has your Blueprint been speaking to you?": {
        "zh": "您的生命蓝图近来向您诉说了什么？",
        "ja": "あなたのブループリントは、何を語りかけてきましたか？",
        "es": "¿Qué te ha estado diciendo tu mapa de vida?",
    },
    "We have received your retreat enquiry": {
        "zh": "我们已收到您的静修营咨询",
        "ja": "リトリートのお問い合わせを受け付けました",
        "es": "Hemos recibido tu consulta sobre el retiro",
    },
    "Your number {number} - the {title}": {
        "zh": "您的数字 {number} - {title}",
        "ja": "あなたの数字 {number} - {title}",
        "es": "Tu número {number} - {title}",
    },
    "Your one-time code": {
        "zh": "您的一次性验证码",
        "ja": "ワンタイム認証コード",
        "es": "Tu código de un solo uso",
    },
    "Visit the site": {
        "zh": "访问网站",
        "ja": "サイトを見る",
        "es": "Visitar el sitio",
    },
    "Welcome": {
        "zh": "欢迎",
        "ja": "ようこそ",
        "es": "Te damos la bienvenida",
    },
    "Your session request is received": {
        "zh": "我们已收到您的咨询预约",
        "ja": "セッションのご予約を受け付けました",
        "es": "Hemos recibido tu solicitud de sesión",
    },
    "Hi {name},": {
        "zh": "{name}，您好：",
        "ja": "{name}、こんにちは。",
        "es": "Hola, {name}:",
    },
    "It expires in {minutes} minutes. If you did not request it, you can ignore this email.": {
        "zh": "验证码将在 {minutes} 分钟后失效。如果这不是您本人的请求，请忽略此邮件。",
        "ja": "コードの有効期限は {minutes} 分です。お心当たりがない場合は、このメールを無視してください。",
        "es": "Vence en {minutes} minutos. Si no lo solicitaste, puedes ignorar este correo.",
    },
    "Keep your vibration high. Stay aligned with your Dharma. And remember -\n**Numbers Say So.**": {
        "zh": "愿您保持高频的能量，与自己的 Dharma（天命）同行。请记得 -\n**Numbers Say So（数字会说话）。**",
        "ja": "波動を高く保ち、あなたのダルマとともに歩んでください。そして忘れないでください -\n**Numbers Say So（数字は語る）。**",
        "es": "Mantén alta tu vibración. Sigue en armonía con tu Dharma. Y recuerda -\n**Numbers Say So (Los números lo dicen).**",
    },
    "Your receipt": {
        "zh": "您的收据",
        "ja": "領収書",
        "es": "Tu recibo",
    },
    "Total paid": {
        "zh": "实付总额",
        "ja": "お支払い合計",
        "es": "Total pagado",
    },
    "Please keep this email as your receipt.": {
        "zh": "请保留此邮件作为收据。",
        "ja": "このメールを領収書として保管してください。",
        "es": "Conserva este correo como recibo.",
    },
    "Download: {title}": {
        "zh": "下载：{title}",
        "ja": "ダウンロード：{title}",
        "es": "Descargar: {title}",
    },
    "Unsubscribe": {
        "zh": "退订",
        "ja": "配信停止",
        "es": "Cancelar suscripción",
    },
    "Namaste, and welcome back.": {
        "zh": "Namaste，欢迎回来。",
        "ja": "Namaste、お帰りなさい。",
        "es": "Namaste, qué gusto saludarte de nuevo.",
    },
    "By now, you've had a little time with your book. Some pages you probably read once and moved on.\nOthers - I'd guess - you read twice, because something in them felt a little too accurate.\nThat's not a coincidence. That's the numbers doing their work.": {
        "zh": "到现在，您已经和这本书相处了一段时间。有些页面，您大概读过一遍就翻过去了。\n而另一些，我猜您读了两遍，因为其中的某些话准得有点出乎意料。\n这不是巧合，这是数字在发挥它们的作用。",
        "ja": "本を手にしてから、少し時間がたちましたね。一度読んで先へ進んだページもあるでしょう。\nでも、二度読んだページもあったのではないでしょうか。どこか、当たりすぎていると感じたからです。\nそれは偶然ではありません。数字が働いているのです。",
        "es": "Ya has pasado un tiempo con tu libro. Algunas páginas seguramente las leíste una vez y seguiste adelante.\nOtras, me imagino, las leíste dos veces, porque algo en ellas te pareció demasiado acertado.\nNo es casualidad. Son los números haciendo su trabajo.",
    },
    "I'd love to hear what landed for you.": {
        "zh": "我很想听听，哪些内容触动了您。",
        "ja": "何が心に残ったか、ぜひ聞かせてください。",
        "es": "Me encantaría saber qué te llegó.",
    },
    "What did you learn about yourself that you didn't expect?\nWhat part of your Chronicle felt like it was written about you, specifically?\nWhere did it challenge you - or confirm something you already knew deep down?": {
        "zh": "关于自己，您有什么意外的发现？\n您的《编年史》中，哪一段读起来就像是专门为您而写？\n它在哪里挑战了您，又在哪里印证了您内心早已知道的事？",
        "ja": "自分について、思いがけない発見はありましたか？\nあなたの「クロニクル」の中で、まさに自分のことだと感じたのはどの部分でしたか？\nどこで問いを投げかけられ、どこで心の奥ですでに知っていたことを確かめましたか？",
        "es": "¿Qué aprendiste de ti que no esperabas?\n¿Qué parte de tu Crónica sentiste que estaba escrita justamente sobre ti?\n¿Dónde te desafió, o te confirmó algo que en el fondo ya sabías?",
    },
    "Just hit reply and tell me. I read every single one myself, and your reflections often become the seed for the next chapter someone else needs.": {
        "zh": "直接回复这封邮件告诉我吧。每一封我都会亲自阅读，您的感悟常常会成为下一章的种子，而那正是另一个人所需要的。",
        "ja": "このメールにそのまま返信して教えてください。すべて私自身が読んでいます。あなたの気づきが、ほかの誰かに必要な次の章の種になることもよくあります。",
        "es": "Solo responde a este correo y cuéntame. Leo cada respuesta personalmente, y tus reflexiones suelen ser la semilla del próximo capítulo que otra persona necesita.",
    },
    "Here's the thing about a book, though - it can only take you as far as the page.\nA personal reading takes you further. It maps your own 9-year cycles, the days that work for you and the ones that don't, so you're not just understanding your pattern - you're finally working with it instead of against it. That's the part a book alone can't give you.": {
        "zh": "不过，书有它的局限：它只能带您走到纸页的尽头。\n个人解读能带您走得更远。它描绘出您自己的九年周期，哪些日子对您有利，哪些日子不利，让您不只是理解自己的模式，而是终于能顺势而行，不再与它对抗。这是单靠一本书无法给您的。",
        "ja": "ただ、本が連れて行けるのはページの終わりまでです。\n個人リーディングは、その先へとご案内します。あなた自身の9年周期、味方になる日とそうでない日を読み解くことで、自分のパターンを理解するだけでなく、逆らわずに活かせるようになります。それは本だけではお渡しできない部分です。",
        "es": "Eso sí, un libro solo puede llevarte hasta donde llega la página.\nUna lectura personal te lleva más lejos. Traza tus propios ciclos de 9 años, los días que te favorecen y los que no, para que no solo entiendas tu patrón, sino que por fin trabajes con él y no en su contra. Esa es la parte que un libro por sí solo no puede darte.",
    },
    "If you've read this far and you're curious what that would look like for you, I'm not going anywhere. Reply to this email, message me on WhatsApp, or book a slot directly through the website - whichever feels easiest.": {
        "zh": "如果您读到这里，并且好奇这对您意味着什么，我一直都在。您可以回复这封邮件、在 WhatsApp 上给我留言，或直接在网站上预约时间，怎么方便怎么来。",
        "ja": "ここまで読んで、自分の場合はどうなのだろうと気になった方、私はいつでもここにいます。このメールへの返信、WhatsApp のメッセージ、ウェブサイトからのご予約、いちばん楽な方法でご連絡ください。",
        "es": "Si has leído hasta aquí y te da curiosidad cómo sería para ti, aquí sigo. Responde a este correo, escríbeme por WhatsApp o reserva una hora directamente en el sitio web, lo que te resulte más fácil.",
    },
    "Book a session": {
        "zh": "预约咨询",
        "ja": "セッションを予約する",
        "es": "Reservar una sesión",
    },
    "If you would like to add anything, simply reply to this email.": {
        "zh": "如果您还想补充什么，直接回复此邮件即可。",
        "ja": "追加でお伝えになりたいことがあれば、このメールにそのままご返信ください。",
        "es": "Si quieres agregar algo, simplemente responde a este correo.",
    },
    "You are receiving this one email because you sent us an enquiry. We will only use your details to reply about the retreat, and to send you occasional news, as you asked.": {
        "zh": "您收到这封邮件，是因为您向我们提交了咨询。我们只会用您的信息回复静修营相关事宜，并按您的意愿偶尔发送最新消息。",
        "ja": "このメールは、お問い合わせをいただいた方に一度だけお送りしています。お客様の情報は、リトリートに関するご返信と、ご希望いただいたお知らせをときどきお送りする目的にのみ使用します。",
        "es": "Recibes este único correo porque nos enviaste una consulta. Solo usaremos tus datos para responderte sobre el retiro y para enviarte novedades de vez en cuando, como pediste.",
    },
    "You are receiving this one email because you sent us an enquiry. We will only use your details to reply about the retreat.": {
        "zh": "您收到这封邮件，是因为您向我们提交了咨询。我们只会用您的信息回复静修营相关事宜。",
        "ja": "このメールは、お問い合わせをいただいた方に一度だけお送りしています。お客様の情報は、リトリートに関するご返信にのみ使用します。",
        "es": "Recibes este único correo porque nos enviaste una consulta. Solo usaremos tus datos para responderte sobre el retiro.",
    },
    "If you have a question about your reading, just reply to this email. I read every reply myself.": {
        "zh": "如果您对解读有任何疑问，直接回复此邮件即可。每一封回信我都会亲自阅读。",
        "ja": "リーディングについてご質問があれば、このメールにご返信ください。お返事はすべて私自身が読んでいます。",
        "es": "Si tienes alguna pregunta sobre tu lectura, solo responde a este correo. Leo cada respuesta personalmente.",
    },
    "Your account is ready. Explore books, sessions and retreats with Sharan Babaji whenever you like.": {
        "zh": "您的账户已就绪。欢迎随时浏览 Sharan Babaji 的书籍、咨询和静修营。",
        "ja": "アカウントの準備ができました。Sharan Babaji の本、セッション、リトリートを、いつでもご覧ください。",
        "es": "Tu cuenta está lista. Explora los libros, las sesiones y los retiros con Sharan Babaji cuando quieras.",
    },
    "Your session requests:": {
        "zh": "您预约的咨询：",
        "ja": "ご予約のセッション：",
        "es": "Tus solicitudes de sesión:",
    },
    "Your session request:": {
        "zh": "您预约的咨询：",
        "ja": "ご予約のセッション：",
        "es": "Tu solicitud de sesión:",
    },
    "A question about your booking?": {
        "zh": "对您的预约有疑问？",
        "ja": "ご予約についてご質問がありますか？",
        "es": "¿Tienes alguna pregunta sobre tu reserva?",
    },
    "Ask Mira, my assistant, on WhatsApp": {
        "zh": "在 WhatsApp 上询问我的助理 Mira",
        "ja": "WhatsAppで私のアシスタントMiraに聞く",
        "es": "Pregúntale a Mira, mi asistente, por WhatsApp",
    },
    "She knows your booking by the phone number you gave us, and can move it to another open time.": {
        "zh": "她会通过您提供的电话号码找到您的预约，并可以为您改到其他空闲时间。",
        "ja": "お知らせいただいた電話番号からご予約を確認し、別の空き時間に変更することもできます。",
        "es": "Encuentra tu reserva por el número de teléfono que nos diste y puede cambiarla a otra hora disponible.",
    },
    "My team will confirm your slot with you personally.": {
        "zh": "我的团队会亲自与您确认时间。",
        "ja": "お時間の確定については、私のチームから直接ご連絡します。",
        "es": "Mi equipo confirmará tu horario contigo personalmente.",
    },
    "Paid: {total}": {
        "zh": "已付款：{total}",
        "ja": "お支払い額：{total}",
        "es": "Pagado: {total}",
    },
    "Wishing you a year of clarity, alignment, and high vibration ✨": {
        "zh": "祝您这一年清明通透、身心和谐、能量满满 ✨",
        "ja": "明晰さと調和、高い波動に満ちた一年になりますように ✨",
        "es": "Te deseo un año de claridad, armonía y alta vibración ✨",
    },
    "Namaste {name},": {
        "zh": "Namaste，{name}：",
        "ja": "Namaste、{name}。",
        "es": "Namaste, {name}:",
    },
    "Thank you for your interest in the Reset Your Life retreat in Rishikesh. We have received your enquiry, and Sharan Babaji or a member of our team will reply to you personally.": {
        "zh": "感谢您关注在瑞诗凯诗举办的 Reset Your Life 静修营。我们已收到您的咨询，Sharan Babaji 或我们的团队成员会亲自回复您。",
        "ja": "リシケシでの Reset Your Life リトリートにご関心をお寄せいただき、ありがとうございます。お問い合わせを受け付けました。Sharan Babaji またはチームのメンバーが直接ご返信いたします。",
        "es": "Gracias por tu interés en el retiro Reset Your Life en Rishikesh. Hemos recibido tu consulta, y Sharan Babaji o alguien de nuestro equipo te responderá personalmente.",
    },
    "Here is a copy of what you sent us:": {
        "zh": "以下是您提交内容的副本：",
        "ja": "お送りいただいた内容の控えです：",
        "es": "Esta es una copia de lo que nos enviaste:",
    },
    "A few days ago you did a free NumberSaySo reading on my website. Your karmic number is **{number} - the {title}**.": {
        "zh": "几天前，您在我的网站上做了一次免费的 NumberSaySo 解读。您的业力数字是 **{number} - {title}**。",
        "ja": "数日前、私のウェブサイトで無料の NumberSaySo リーディングを受けてくださいましたね。あなたのカルマナンバーは **{number} - {title}** です。",
        "es": "Hace unos días hiciste una lectura gratuita de NumberSaySo en mi sitio web. Tu número kármico es **{number} - {title}**.",
    },
    "The free reading gives you the outline. Your book fills it in, chapter by chapter, written for your number only.": {
        "zh": "免费解读给您的是轮廓。而属于您的那本书会一章一章地把它补全，只为您的数字而写。",
        "ja": "無料リーディングでお見せしたのは輪郭です。あなたの本は、あなたの数字のためだけに書かれ、一章ずつその中身を満たしていきます。",
        "es": "La lectura gratuita te da el esbozo. Tu libro lo completa, capítulo a capítulo, escrito solo para tu número.",
    },
    "If something in your reading felt true, this is the place to go deeper.": {
        "zh": "如果解读中有什么让您觉得说中了，这里就是深入了解的地方。",
        "ja": "リーディングの中に「そのとおりだ」と感じたことがあれば、ここからさらに深く知ることができます。",
        "es": "Si algo de tu lectura te pareció cierto, este es el lugar para profundizar.",
    },
    "See Book {number} - {title}": {
        "zh": "查看第 {number} 本 - {title}",
        "ja": "ブック {number} を見る - {title}",
        "es": "Ver el libro {number} - {title}",
    },
    "Need help?": {
        "zh": "需要帮助？",
        "ja": "お困りですか？",
        "es": "¿Necesitas ayuda?",
    },
    "Namaste, {name}.": {
        "zh": "Namaste，{name}。",
        "ja": "Namaste、{name}。",
        "es": "Namaste, {name}.",
    },
    "Thank you - your payment is received and your session is on its way to being confirmed.": {
        "zh": "谢谢您 - 我们已收到您的付款，您的咨询正在安排确认中。",
        "ja": "ありがとうございます。お支払いを確認いたしました。セッションの確定手続きを進めています。",
        "es": "Gracias - recibimos tu pago y tu sesión está en camino de ser confirmada.",
    },
    " - your link is being prepared, just reply to this email.": {
        "zh": " - 您的链接正在准备中，请直接回复此邮件。",
        "ja": " - リンクを準備中です。このメールにそのままご返信ください。",
        "es": " - estamos preparando tu enlace, solo responde a este correo.",
    },
    "🙏 Namaste {name},": {
        "zh": "🙏 Namaste，{name}：",
        "ja": "🙏 Namaste、{name}。",
        "es": "🙏 Namaste, {name}:",
    },
    "Happy Birthday from all of us at My LifeChoices!": {
        "zh": "My LifeChoices 全体成员祝您生日快乐！",
        "ja": "My LifeChoices 一同より、お誕生日おめでとうございます！",
        "es": "¡Feliz cumpleaños de parte de todo el equipo de My LifeChoices!",
    },
    "Today isn't just another day on the calendar - it's the start of a brand new cycle around the sun for you. A fresh set of numbers, a fresh set of possibilities.": {
        "zh": "今天不只是日历上普通的一天，它是您环绕太阳新一轮旅程的开始。一组全新的数字，一片全新的可能。",
        "ja": "今日は、カレンダーの上のただの一日ではありません。太陽をめぐる、あなたの新しいサイクルの始まりです。新しい数字と、新しい可能性が待っています。",
        "es": "Hoy no es un día más en el calendario: es el comienzo de un nuevo ciclo alrededor del Sol para ti. Nuevos números, nuevas posibilidades.",
    },
    "I'm Sharan Ji Baba, and on this day especially, I like to remind the NumberSaysSo family: your birthday is when your personal energy resets. It's the best time to pause, reflect, and ask - what do I want this year to carry?": {
        "zh": "我是 Sharan Ji Baba。特别是在这一天，我想提醒 NumberSaysSo 大家庭：生日是您个人能量重新启动的时刻。这是停下来、静心回顾并问问自己的最好时机 - 我希望这一年承载什么？",
        "ja": "Sharan Ji Baba です。この日にはとくに、NumberSaysSo ファミリーの皆さんにお伝えしたいことがあります。誕生日は、あなた個人のエネルギーがリセットされる日です。立ち止まり、振り返り、自分に問いかけるのに最もよい時です - この一年に、何を託したいだろうか？",
        "es": "Soy Sharan Ji Baba, y en este día en especial me gusta recordarle a la familia NumberSaysSo que tu cumpleaños es cuando tu energía personal se renueva. Es el mejor momento para hacer una pausa, reflexionar y preguntarte: ¿qué quiero que traiga este año?",
    },
    "If you've ever been curious about what your numbers say about the year ahead - your 9-year cycles, what's opening up, what's winding down - this is the perfect moment for a personal reading.": {
        "zh": "如果您曾好奇，数字对未来一年说了什么 - 您的九年周期、正在开启的、正在收尾的 - 现在正是做一次个人解读的最佳时机。",
        "ja": "これからの一年について数字が何を語っているのか、気になったことはありませんか。9年周期、開いていくもの、終わりに向かうもの。今こそ、個人リーディングにぴったりの時です。",
        "es": "Si alguna vez has sentido curiosidad por lo que dicen tus números sobre el año que viene - tus ciclos de 9 años, lo que se abre, lo que se cierra - este es el momento perfecto para una lectura personal.",
    },
    "Whenever you're ready, I'm just a message away 👇": {
        "zh": "当您准备好时，给我留言就好 👇",
        "ja": "準備ができたら、いつでもメッセージをください 👇",
        "es": "Cuando quieras, estoy a un mensaje de distancia 👇",
    },
    "Book a personal reading": {
        "zh": "预约个人解读",
        "ja": "個人リーディングを予約する",
        "es": "Reservar una lectura personal",
    },
    "Keep shining,": {
        "zh": "愿您一直闪耀，",
        "ja": "これからも輝き続けてください。",
        "es": "Sigue brillando,",
    },
    "there": {
        "zh": "朋友",
        "ja": "大切なあなた",
        "es": "alma amiga",
    },
    "Welcome, {name}!": {
        "zh": "欢迎您，{name}！",
        "ja": "ようこそ、{name}！",
        "es": "¡Te damos la bienvenida, {name}!",
    },
    "Take your time with it. If anything doesn't open, just reply to this email and we'll sort it out.": {
        "zh": "慢慢享用。如果有任何文件打不开，直接回复此邮件，我们会为您解决。",
        "ja": "どうぞゆっくりお楽しみください。開けないものがあれば、このメールにご返信ください。こちらで対応いたします。",
        "es": "Tómate tu tiempo. Si algo no se abre, solo responde a este correo y lo resolvemos.",
    },
    "I firmly believe foreknowledge is power. If you know what's coming, you can meet it differently. So take your time, sit with what resonates, and let the rest go.": {
        "zh": "我深信，预知就是力量。如果您知道什么将要到来，就能以不同的方式迎接它。所以请慢慢来，与触动您的内容静静相处，其余的就让它过去。",
        "ja": "先を知ることは力になると、私は固く信じています。何が来るかを知っていれば、違う迎え方ができます。ですから急がずに、心に響くものと向き合い、あとは手放してください。",
        "es": "Creo firmemente que saber de antemano es poder. Si sabes lo que viene, puedes recibirlo de otra manera. Así que tómate tu tiempo, quédate con lo que resuena en ti y deja ir el resto.",
    },
    "And if this book leaves you wanting more -\nA personal reading decodes your specific 9-year cycles, so you catch the pitfalls and negotiate success.": {
        "zh": "如果读完这本书，您还想了解更多 -\n个人解读会解开您专属的九年周期，让您避开陷阱，稳步走向成功。",
        "ja": "そして、この本を読んでもっと知りたくなったら -\n個人リーディングは、あなた固有の9年周期を読み解きます。落とし穴に気づき、成功への道を切りひらくために。",
        "es": "Y si este libro te deja con ganas de más -\nUna lectura personal descifra tus propios ciclos de 9 años, para que veas a tiempo los tropiezos y te abras camino al éxito.",
    },
    "If that calls to you, you're always welcome to book a session, whenever it feels right.": {
        "zh": "如果这正合您的心意，欢迎您在觉得合适的时候随时预约咨询。",
        "ja": "心が動いたら、あなたがよいと感じた時に、いつでもセッションをご予約ください。",
        "es": "Si eso te llama, siempre puedes reservar una sesión, cuando sientas que es el momento.",
    },
    "P.S. If you are reading this together, go and make your partner a cup of tea. Chapter 3 will explain why.": {
        "zh": "附言：如果你们正一起读这封信，快去给伴侣泡杯茶吧。第 3 章会告诉您为什么。",
        "ja": "追伸：おふたりで読んでいるなら、パートナーにお茶を一杯いれてあげてください。理由は第3章にあります。",
        "es": "P. D. Si están leyendo esto juntos, ve a prepararle una taza de té a tu pareja. El capítulo 3 te explicará por qué.",
    },
    "Thank you - your payment is received and your download is ready.": {
        "zh": "谢谢您 - 我们已收到您的付款，您的下载已准备好。",
        "ja": "ありがとうございます。お支払いを確認いたしました。ダウンロードの準備ができています。",
        "es": "Gracias - recibimos tu pago y tu descarga está lista.",
    },
    "Namaste, and welcome.": {
        "zh": "Namaste，欢迎您。",
        "ja": "Namaste、ようこそ。",
        "es": "Namaste, te doy la bienvenida.",
    },
    "You just did more than buy a book. You stepped into your Cosmic Blueprint.\nI'm Sharan Ji Baba. For half a lifetime, I've dived into the deep end of Vedic, Chinese, and Egyptian energy sciences, astrology, and yogic practice - so you don't have to drown in the shallow end of life's confusion.": {
        "zh": "您所做的不只是买了一本书，您已走进自己的宇宙蓝图。\n我是 Sharan Ji Baba。半生以来，我潜入吠陀、中国与埃及能量科学、占星学和瑜伽修行的深处，好让您不必在人生困惑的浅滩中挣扎。",
        "ja": "あなたは本を買っただけではありません。ご自身の「宇宙のブループリント」へと足を踏み入れたのです。\nSharan Ji Baba です。私は半生をかけて、ヴェーダ、中国、エジプトのエネルギー科学、占星術、ヨガの実践の深みに潜ってきました。あなたが人生の迷いの浅瀬で溺れずにすむように。",
        "es": "Hiciste mucho más que comprar un libro. Entraste en tu mapa cósmico.\nSoy Sharan Ji Baba. Durante media vida me he sumergido en lo más profundo de las ciencias energéticas védicas, chinas y egipcias, la astrología y la práctica yóguica, para que tú no tengas que ahogarte en la orilla de las confusiones de la vida.",
    },
    "What you're holding is your blueprint and your stepping stones. Woven through it is something more: the Chronicle of Suryaloka - the story behind the numbers, of a King and Queen who were also a Sun and a Moon, and seven children who became seven planets. Read it as guidance. Read it as myth. Either way, it's here to show you what the numbers have been trying to tell you all along.": {
        "zh": "您手中的，是您的蓝图，也是您的垫脚石。其中还织入了更多：《苏利亚洛卡编年史》（Chronicle of Suryaloka）- 数字背后的故事，讲述一位国王和一位王后，他们也是太阳与月亮，还有化作七颗行星的七个孩子。您可以把它当作指引来读，也可以当作神话来读。无论哪一种，它都在向您展示数字一直以来想告诉您的事。",
        "ja": "お手元にあるのは、あなたのブループリントであり、歩みを支える飛び石です。そこにはもうひとつ、「スーリヤローカ年代記（Chronicle of Suryaloka）」が織り込まれています。数字の背後にある物語、太陽と月でもあった王と王妃、そして七つの惑星となった七人の子どもたちの物語です。導きとして読んでも、神話として読んでもかまいません。いずれにしても、数字がずっとあなたに伝えようとしてきたことを見せてくれます。",
        "es": "Lo que tienes en tus manos es tu mapa y las piedras de tu camino. Entretejido en él hay algo más: la Crónica de Suryaloka, la historia detrás de los números, la de un Rey y una Reina que eran también el Sol y la Luna, y de siete hijos que se convirtieron en siete planetas. Léela como guía. Léela como mito. De cualquier forma, está aquí para mostrarte lo que los números han intentado decirte desde siempre.",
    },
    "**Your first evening, in four easy steps**\n1. Put the kettle on. This is important.\n2. Add up the digits of your birth date until one number is left. That is your Number. Do the same for your partner.\n3. Read your love language in Chapter 3, then your partner's. Read theirs twice.\n4. Find your pair in Chapter 4, and agree on your safe word. We suggest \"Pineapple\".": {
        "zh": "**你们的第一个夜晚，轻松四步**\n1. 先烧一壶水泡茶。这很重要。\n2. 把您出生日期的数字相加，直到只剩一位数。那就是您的数字。也为您的伴侣算一算。\n3. 在第 3 章读您的爱的语言，再读伴侣的。伴侣的请读两遍。\n4. 在第 4 章找到你们的组合，并约定一个安全词。我们推荐“菠萝”。",
        "ja": "**はじめての夜の、かんたん4ステップ**\n1. お湯を沸かしてお茶の用意を。これは大事です。\n2. 生年月日の数字を、ひと桁になるまで足します。それがあなたの数字です。パートナーの分も同じように計算してください。\n3. 第3章であなたの愛の言語を読み、次にパートナーの分を読みます。パートナーの分は二度読んでください。\n4. 第4章でおふたりの組み合わせを見つけ、合言葉を決めましょう。おすすめは「パイナップル」です。",
        "es": "**Su primera noche, en cuatro pasos sencillos**\n1. Pon a calentar el agua para el té. Es importante.\n2. Suma los dígitos de tu fecha de nacimiento hasta que quede un solo número. Ese es tu Número. Haz lo mismo con tu pareja.\n3. Lee tu lenguaje del amor en el capítulo 3, y luego el de tu pareja. El suyo, léelo dos veces.\n4. Busquen su combinación en el capítulo 4 y acuerden su palabra de seguridad. Sugerimos \"Piña\".",
    },
    "You will meet Jack and Jill along the way. Yes, those two. They are still together, they still go up that hill every morning, and these days they take the lift.": {
        "zh": "一路上您会遇见 Jack 和 Jill。没错，就是童谣里的那一对。他们还在一起，还是每天早上爬那座小山，只不过现在改坐电梯了。",
        "ja": "途中で Jack と Jill に出会います。そう、あの童謡のふたりです。今も一緒で、毎朝あの丘に登っています。ただし最近はエレベーターで。",
        "es": "En el camino conocerás a Jack y Jill. Sí, los de la canción infantil. Siguen juntos, siguen subiendo esa colina cada mañana, y ahora toman el ascensor.",
    },
    "**Want the whole picture?** The book gives you the language. A personal Compatibility Matrix reading gives you the whole conversation: both of your full matrices, your Together matrix, and remedies chosen just for the two of you.": {
        "zh": "**想看到全貌？** 书给您的是语言。而个人的合盘矩阵解读给您的是完整的对话：你们各自的完整矩阵、两人共同的矩阵，以及专为你们俩挑选的调和方法。",
        "ja": "**全体像を知りたくなったら。** 本がお渡しするのは言葉です。個人の相性マトリックス・リーディングでは、会話のすべてをお届けします。おふたりそれぞれの完全なマトリックス、ふたりの「一緒の」マトリックス、そしておふたりのためだけに選んだ調和の方法です。",
        "es": "**¿Quieres ver el panorama completo?** El libro te da el lenguaje. Una lectura personal de la Matriz de Compatibilidad te da la conversación entera: las matrices completas de ambos, su matriz en común y remedios elegidos solo para ustedes dos.",
    },
    "Dear {name},": {
        "zh": "亲爱的 {name}：",
        "ja": "親愛なる{name}へ",
        "es": "Hola, {name}:",
    },
    "Thank you, from the bottom of my old heart. Your copy of The Old Fart's Guide to Love by Numbers is ready and waiting for you.": {
        "zh": "我这颗老心由衷地感谢您。您的《老顽童指南：数字里的爱情》已准备好，正等着您。",
        "ja": "この老いた心の底から、ありがとうございます。「じいさんのガイド：数字でわかる愛」の用意ができ、あなたをお待ちしています。",
        "es": "Gracias, desde el fondo de mi viejo corazón. Tu ejemplar de La guía del Viejo Cascarrabias sobre el amor según los números está listo y te espera.",
    },
    "Whether you have been together five years or fifty, this little book is here to help the two of you speak more kindly, understand each other's ways, laugh a little more, and always make up before bedtime.": {
        "zh": "无论你们相伴五年还是五十年，这本小书都想帮助你们俩说话更温柔，更懂彼此的脾性，多一些欢笑，并且总能在睡前和好。",
        "ja": "一緒になって5年でも50年でも、この小さな本は、おふたりがもっとやさしく語り合い、互いの流儀を理解し、もう少し多く笑い、そして眠る前には必ず仲直りするためのお手伝いをします。",
        "es": "Ya sea que lleven juntos cinco años o cincuenta, este librito está aquí para ayudarles a hablarse con más cariño, entender la manera de ser del otro, reír un poco más y reconciliarse siempre antes de dormir.",
    },
    "**Your copy is ready -** here's your one-time, non-editable download link. It's yours alone, so save it somewhere safe once you've claimed it. (Your book and its little Book Guide are both inside.)": {
        "zh": "**您的书已准备好 -** 以下是您专属的一次性下载链接（文件不可编辑）。它只属于您，下载后请妥善保存。（书和附带的小导读都在里面。）",
        "ja": "**ご用意ができました -** あなた専用の一回限りのダウンロードリンクです（ファイルは編集できません）。あなただけのものですので、ダウンロード後は大切に保管してください。（本と小さなブックガイドの両方が入っています。）",
        "es": "**Tu ejemplar está listo -** aquí tienes tu enlace de descarga, personal, de un solo uso y no editable. Es solo tuyo, así que guárdalo en un lugar seguro en cuanto lo descargues. (Tu libro y su pequeña guía de lectura están dentro.)",
    },
    "Book your reading": {
        "zh": "预约您的解读",
        "ja": "リーディングを予約する",
        "es": "Reserva tu lectura",
    },
    "{day}, {time} Singapore time{own} (to be confirmed)": {
        "zh": "{day} {time}（新加坡时间）{own}（待确认）",
        "ja": "{day} {time}（シンガポール時間）{own}（確定前）",
        "es": "{day}, {time}, hora de Singapur{own} (por confirmar)",
    },
    " - your time: {when}": {
        "zh": " - 您的当地时间：{when}",
        "ja": " - お客様の現地時間：{when}",
        "es": " - tu hora: {when}",
    },
    "{day}, {time} in {city}": {
        "zh": "{day} {time}（{city}）",
        "ja": "{day} {time}（{city}）",
        "es": "{day}, {time} en {city}",
    },
    "Your copy is ready.": {
        "zh": "您的电子书已准备好。",
        "ja": "ダウンロードの準備ができました。",
        "es": "Tu ejemplar está listo.",
    },
    "Your copy is ready in English. It is not available in your language yet.": {
        "zh": "英文版已准备好。目前还没有中文版。",
        "ja": "英語版のご用意ができました。日本語版はまだございません。",
        "es": "Tu ejemplar está listo en inglés. Todavía no está disponible en español.",
    },
    "Download in {language}": {
        "zh": "下载{language}版",
        "ja": "{language}版をダウンロード",
        "es": "Descargar en {language}",
    },
    "Prefer another language? They are all included:": {
        "zh": "想要其他语言？您的购买已包含所有语言版本：",
        "ja": "ほかの言語をご希望ですか。ご購入にすべて含まれています：",
        "es": "¿Prefieres otro idioma? Están todos incluidos:",
    },
    "Go to My purchases": {
        "zh": "前往“我的购买”",
        "ja": "購入履歴へ",
        "es": "Ir a Mis compras",
    },
    "Unsubscribe?": {
        "zh": "确定退订？",
        "ja": "配信を停止しますか？",
        "es": "¿Cancelar la suscripción?",
    },
    "You will stop receiving follow-ups, birthday wishes and newsletters. Order and account emails will still reach you.": {
        "zh": "您将不再收到后续跟进、生日祝福和电子通讯。订单和账户邮件仍会照常发送。",
        "ja": "フォローアップ、お誕生日のメッセージ、ニュースレターが届かなくなります。ご注文とアカウントに関するメールは引き続き届きます。",
        "es": "Dejarás de recibir mensajes de seguimiento, saludos de cumpleaños y boletines. Los correos de pedidos y de tu cuenta te seguirán llegando.",
    },
    "You are unsubscribed": {
        "zh": "您已退订",
        "ja": "配信を停止しました",
        "es": "Suscripción cancelada",
    },
    "You will no longer receive our marketing emails. You can switch them back on any time from your profile.": {
        "zh": "您将不再收到我们的推广邮件。您可以随时在个人资料中重新开启。",
        "ja": "今後、ご案内メールは届きません。プロフィールからいつでも再開できます。",
        "es": "Ya no recibirás nuestros correos promocionales. Puedes volver a activarlos cuando quieras desde tu perfil.",
    },
    "Back to My LifeChoices": {
        "zh": "返回 My LifeChoices",
        "ja": "My LifeChoices に戻る",
        "es": "Volver a My LifeChoices",
    },
    "Yes, unsubscribe me": {
        "zh": "是的，退订",
        "ja": "はい、配信を停止します",
        "es": "Sí, cancelar mi suscripción",
    },
    "friend": {
        "zh": "朋友",
        "ja": "大切なあなた",
        "es": "alma amiga",
    },
    "Use this code to verify your email:": {
        "zh": "请使用此验证码验证您的电子邮箱：",
        "ja": "メールアドレスの確認には、次のコードをご使用ください：",
        "es": "Usa este código para verificar tu correo:",
    },
    "Use this code to reset your password:": {
        "zh": "请使用此验证码重设您的密码：",
        "ja": "パスワードの再設定には、次のコードをご使用ください：",
        "es": "Usa este código para restablecer tu contraseña:",
    },
    "Important: Welcome to the World of NumberSaysSo - Your Book Is Ready": {
        "zh": "重要：欢迎来到 NumberSaysSo 的世界 - 您的书已准备好",
        "ja": "重要：NumberSaysSo の世界へようこそ - ご購入の本の用意ができました",
        "es": "Importante: te damos la bienvenida al mundo de NumberSaysSo - Tu libro está listo",
    },
    "Welcome to the World of NumberSaysSo": {
        "zh": "NumberSaysSo",
        "ja": "NumberSaysSo",
        "es": "NumberSaysSo",
    },
    "Your copy of The Old Fart's Guide to Love by Numbers is ready": {
        "zh": "您的《老顽童指南：数字里的爱情》（Love by Numbers）已准备好",
        "ja": "「じいさんのガイド：数字でわかる愛」（Love by Numbers）の用意ができました",
        "es": "Tu guía del Viejo Cascarrabias sobre el amor según los números (Love by Numbers) está lista",
    },
    "Receipt number": {
        "zh": "收据编号",
        "ja": "領収書番号",
        "es": "Número de recibo",
    },
    "Date paid": {
        "zh": "付款日期",
        "ja": "お支払い日",
        "es": "Fecha de pago",
    },
    "Payment reference": {
        "zh": "付款参考号",
        "ja": "お支払い参照番号",
        "es": "Referencia de pago",
    },
    "With warmth and light,": {
        "zh": "愿温暖与光明与您同在，",
        "ja": "ぬくもりと光をこめて、",
        "es": "Con calidez y luz,",
    },
    "With love, laughter and reading glasses,": {
        "zh": "带着爱、欢笑和老花镜，",
        "ja": "愛と笑いと老眼鏡をこめて、",
        "es": "Con amor, risas y lentes para leer,",
    },
    "Name": {
        "zh": "姓名",
        "ja": "お名前",
        "es": "Nombre",
    },
    "Email": {
        "zh": "电子邮箱",
        "ja": "メールアドレス",
        "es": "Correo electrónico",
    },
    "Phone / WhatsApp": {
        "zh": "电话 / WhatsApp",
        "ja": "電話番号 / WhatsApp",
        "es": "Teléfono / WhatsApp",
    },
    "Country": {
        "zh": "国家/地区",
        "ja": "国",
        "es": "País",
    },
    "Preferred dates": {
        "zh": "希望的日期",
        "ja": "ご希望の日程",
        "es": "Fechas preferidas",
    },
    "Guests": {
        "zh": "人数",
        "ja": "人数",
        "es": "Personas",
    },
    "Room": {
        "zh": "房型",
        "ja": "お部屋",
        "es": "Habitación",
    },
    "Message": {
        "zh": "留言",
        "ja": "メッセージ",
        "es": "Mensaje",
    },
    "You are receiving this because you shopped with us.": {
        "zh": "您收到此邮件，是因为您曾在我们这里购物。",
        "ja": "このメールは、当店でお買い物をされた方にお送りしています。",
        "es": "Recibes este correo porque compraste con nosotros.",
    },
    "You are receiving this because you did a free NumberSaySo reading on our website and asked us to stay in touch.": {
        "zh": "您收到此邮件，是因为您在我们的网站上做了免费的 NumberSaySo 解读，并同意与我们保持联系。",
        "ja": "このメールは、当サイトで無料の NumberSaySo リーディングを受け、ご連絡に同意された方にお送りしています。",
        "es": "Recibes este correo porque hiciste una lectura gratuita de NumberSaySo en nuestro sitio y nos pediste seguir en contacto.",
    },
    "For your security, these links work for {days} days. After that, sign in at {site} (or create an account with this same email address) and open My purchases on your profile for a fresh one.": {
        "zh": "为了您的安全，这些链接在 {days} 天内有效。之后请登录 {site}（或用同一邮箱地址注册账户），在个人资料的“我的购买”中获取新链接。",
        "ja": "安全のため、これらのリンクの有効期間は {days} 日間です。その後は {site} にログイン（または同じメールアドレスでアカウントを作成）し、プロフィールの「購入履歴」から新しいリンクを取得してください。",
        "es": "Por tu seguridad, estos enlaces funcionan durante {days} días. Después, inicia sesión en {site} (o crea una cuenta con este mismo correo) y abre Mis compras en tu perfil para obtener uno nuevo.",
    },
    "For your security, this link works for {days} days. After that, sign in at {site} (or create an account with this same email address) and open My purchases on your profile for a fresh one.": {
        "zh": "为了您的安全，此链接在 {days} 天内有效。之后请登录 {site}（或用同一邮箱地址注册账户），在个人资料的“我的购买”中获取新链接。",
        "ja": "安全のため、このリンクの有効期間は {days} 日間です。その後は {site} にログイン（または同じメールアドレスでアカウントを作成）し、プロフィールの「購入履歴」から新しいリンクを取得してください。",
        "es": "Por tu seguridad, este enlace funciona durante {days} días. Después, inicia sesión en {site} (o crea una cuenta con este mismo correo) y abre Mis compras en tu perfil para obtener uno nuevo.",
    },
    "Twin share": {
        "zh": "双人间（合住）",
        "ja": "ツイン（相部屋）",
        "es": "Habitación compartida",
    },
    "Private room": {
        "zh": "单人间",
        "ja": "個室",
        "es": "Habitación individual",
    },
    "Not sure yet": {
        "zh": "尚未确定",
        "ja": "まだ決めていない",
        "es": "Aún no lo sé",
    },
    "Idealistic Innovator": {
        "zh": "理想型创新者",
        "ja": "理想型のイノベーター",
        "es": "Innovador idealista",
    },
    "Pragmatic Negotiator": {
        "zh": "务实型协调者",
        "ja": "実務型のネゴシエーター",
        "es": "Negociador pragmático",
    },
    "Realistic Taskmaster": {
        "zh": "现实型执行者",
        "ja": "現実型のタスクマスター",
        "es": "Organizador realista",
    },
    "Idealistic Strategist": {
        "zh": "理想型策略家",
        "ja": "理想型のストラテジスト",
        "es": "Estratega idealista",
    },
    "Pragmatic Architect": {
        "zh": "务实型建筑师",
        "ja": "実務型のアーキテクト",
        "es": "Arquitecto pragmático",
    },
    "Realistic Protector": {
        "zh": "现实型守护者",
        "ja": "現実型のプロテクター",
        "es": "Protector realista",
    },
    "Idealistic Spiritualist": {
        "zh": "理想型灵性者",
        "ja": "理想型のスピリチュアリスト",
        "es": "Espiritualista idealista",
    },
    "Pragmatic Commander": {
        "zh": "务实型统帅",
        "ja": "実務型のコマンダー",
        "es": "Comandante pragmático",
    },
    "Realistic Creator": {
        "zh": "现实型创造者",
        "ja": "現実型のクリエイター",
        "es": "Creador realista",
    },
    "This download link has expired": {
        "zh": "此下载链接已过期",
        "ja": "このダウンロードリンクは有効期限が切れています",
        "es": "Este enlace de descarga ha vencido",
    },
    "For your security, download links only work for a limited time. Sign in (or create an account with the email you bought with) and open My purchases on your profile for a fresh link. If you need help, just reply to your order email.": {
        "zh": "为了您的安全，下载链接只在限定时间内有效。请登录（或用购买时的邮箱注册账户），并在个人资料的“我的购买”中获取新链接。如需帮助，请直接回复您的订单邮件。",
        "ja": "安全のため、ダウンロードリンクには有効期限があります。ログイン（またはご購入時のメールアドレスでアカウントを作成）して、プロフィールの「購入履歴」から新しいリンクを取得してください。お困りの場合は、ご注文のメールにご返信ください。",
        "es": "Por tu seguridad, los enlaces de descarga solo funcionan por un tiempo limitado. Inicia sesión (o crea una cuenta con el correo que usaste al comprar) y abre Mis compras en tu perfil para obtener uno nuevo. Si necesitas ayuda, solo responde al correo de tu pedido.",
    },
    "This download link is not valid": {
        "zh": "此下载链接无效",
        "ja": "このダウンロードリンクは無効です",
        "es": "Este enlace de descarga no es válido",
    },
    "The link looks incomplete or was changed. Please use the link from your order email, or sign in and open My purchases on your profile.": {
        "zh": "链接似乎不完整或已被更改。请使用订单邮件中的链接，或登录后打开个人资料中的“我的购买”。",
        "ja": "リンクが不完全か、変更されているようです。ご注文のメールにあるリンクを使うか、ログインしてプロフィールの「購入履歴」を開いてください。",
        "es": "El enlace parece incompleto o fue modificado. Usa el enlace del correo de tu pedido, o inicia sesión y abre Mis compras en tu perfil.",
    },
    "This language is not available right now": {
        "zh": "该语言目前无法提供",
        "ja": "この言語は現在ご利用いただけません",
        "es": "Este idioma no está disponible en este momento",
    },
    "Open the link from your order email again to see the languages you can download today.": {
        "zh": "请重新打开订单邮件中的链接，查看目前可下载的语言。",
        "ja": "ご注文のメールのリンクをもう一度開くと、現在ダウンロードできる言語をご確認いただけます。",
        "es": "Abre de nuevo el enlace del correo de tu pedido para ver los idiomas que puedes descargar hoy.",
    },
    "We could not prepare your download": {
        "zh": "我们无法准备您的下载",
        "ja": "ダウンロードの準備ができませんでした",
        "es": "No pudimos preparar tu descarga",
    },
    "Something went wrong on our side. Please try again in a few minutes, or reply to your order email and we will send your copy.": {
        "zh": "我们这边出了点问题。请几分钟后再试，或回复您的订单邮件，我们会把您的书发给您。",
        "ja": "こちら側で問題が発生しました。数分後にもう一度お試しいただくか、ご注文のメールにご返信ください。こちらからお送りいたします。",
        "es": "Algo falló de nuestro lado. Inténtalo de nuevo en unos minutos, o responde al correo de tu pedido y te enviaremos tu ejemplar.",
    },
    "This link is not valid": {
        "zh": "此链接无效",
        "ja": "このリンクは無効です",
        "es": "Este enlace no es válido",
    },
    "The unsubscribe link looks incomplete or was altered. Please use the link from your latest email.": {
        "zh": "退订链接似乎不完整或已被更改。请使用您最近一封邮件中的链接。",
        "ja": "配信停止のリンクが不完全か、変更されているようです。最新のメールにあるリンクをお使いください。",
        "es": "El enlace para cancelar la suscripción parece incompleto o fue modificado. Usa el enlace de tu correo más reciente.",
    },
    "Your download": {
        "zh": "您的下载",
        "ja": "ダウンロード",
        "es": "Tu descarga",
    },
    "The Numbers Say So": {
        "zh": "The Numbers Say So（数字会说话）",
        "ja": "The Numbers Say So（数字は語る）",
        "es": "The Numbers Say So (Los números lo dicen)",
    },
    "The Old Fart's Guide to Ayurveda": {
        "zh": "老顽童指南：阿育吠陀",
        "ja": "じいさんのガイド：アーユルヴェーダ",
        "es": "La guía del Viejo Cascarrabias sobre el Ayurveda",
    },
    "Baba Ji presents - with the Ayurveda Plants Guide": {
        "zh": "Baba Ji 呈献 - 附阿育吠陀植物指南",
        "ja": "Baba Ji がお届けする一冊 - アーユルヴェーダ植物ガイド付き",
        "es": "Baba Ji presenta - con la guía de plantas del Ayurveda",
    },
    "The Old Fart's Guide to Savings & Forex Trading": {
        "zh": "老顽童指南：储蓄与外汇交易",
        "ja": "じいさんのガイド：貯蓄と FX トレード",
        "es": "La guía del Viejo Cascarrabias sobre el ahorro y el trading de divisas",
    },
    "Plain wisdom from the Dollar-Mark desk - with the Trade Ruler booklet": {
        "zh": "来自 Dollar-Mark 交易台的朴实智慧 - 附 Trade Ruler 手册",
        "ja": "Dollar-Mark デスクからの飾らない知恵 - Trade Ruler 小冊子付き",
        "es": "Sabiduría sencilla desde el escritorio Dollar-Mark - con el cuadernillo Trade Ruler",
    },
    "The Old Fart's Guide to Vedic Gods": {
        "zh": "老顽童指南：吠陀诸神",
        "ja": "じいさんのガイド：ヴェーダの神々",
        "es": "La guía del Viejo Cascarrabias sobre los dioses védicos",
    },
    "Meet the gods · Know the stories · Chant the mantras - with the Mantras companion": {
        "zh": "认识诸神 · 了解故事 · 诵念曼陀罗 - 附曼陀罗手册",
        "ja": "神々に出会う · 物語を知る · マントラを唱える - マントラ集付き",
        "es": "Conoce a los dioses · Conoce sus historias · Canta los mantras - con el cuadernillo de mantras",
    },
    "The Old Fart's Guide to Vedic Sages": {
        "zh": "老顽童指南：吠陀圣贤",
        "ja": "じいさんのガイド：ヴェーダの聖者たち",
        "es": "La guía del Viejo Cascarrabias sobre los sabios védicos",
    },
    "The Rishis, Sages and Masters of India - with the Mantras companion": {
        "zh": "印度的仙人、圣贤与大师 - 附曼陀罗手册",
        "ja": "インドのリシ、聖者、師たち - マントラ集付き",
        "es": "Los rishis, sabios y maestros de la India - con el cuadernillo de mantras",
    },
    "The Old Fart's Guide to Claude": {
        "zh": "老顽童指南：Claude",
        "ja": "じいさんのガイド：Claude",
        "es": "La guía del Viejo Cascarrabias sobre Claude",
    },
    "Nine books in one - with Baba Ji's Prompt Book": {
        "zh": "九书合一 - 附 Baba Ji 的提示词手册",
        "ja": "9冊を1冊に - Baba Ji のプロンプト集付き",
        "es": "Nueve libros en uno - con el libro de prompts de Baba Ji",
    },
    "The Old Fart's Guide to Love by Numbers": {
        "zh": "老顽童指南：数字里的爱情",
        "ja": "じいさんのガイド：数字でわかる愛",
        "es": "La guía del Viejo Cascarrabias sobre el amor según los números",
    },
    "Romance, partnerships and a pineapple - with the Book Guide": {
        "zh": "浪漫、伴侣关系，还有一颗菠萝 - 附小导读",
        "ja": "ロマンス、パートナーシップ、そしてパイナップル - ブックガイド付き",
        "es": "Romance, parejas y una piña - con la guía de lectura",
    },
    "Numerology Session": {
        "zh": "数字命理咨询",
        "ja": "数秘術セッション",
        "es": "Sesión de numerología",
    },
    "One-to-one with Sharan Babaji": {
        "zh": "与 Sharan Babaji 一对一",
        "ja": "Sharan Babaji とのマンツーマン",
        "es": "Uno a uno con Sharan Babaji",
    },
    "Meditation & Yogic Breathwork Session": {
        "zh": "冥想与瑜伽呼吸法咨询",
        "ja": "瞑想とヨガの呼吸法セッション",
        "es": "Sesión de meditación y respiración yóguica",
    },
    "Chakra Reading Session": {
        "zh": "脉轮解读咨询",
        "ja": "チャクラリーディング・セッション",
        "es": "Sesión de lectura de chakras",
    },
    "Retreats with Sharan Babaji": {
        "zh": "与 Sharan Babaji 同行的静修营",
        "ja": "Sharan Babaji とのリトリート",
        "es": "Retiros con Sharan Babaji",
    },
    "Enquire for upcoming retreats": {
        "zh": "咨询即将举办的静修营",
        "ja": "今後のリトリートについてのお問い合わせ",
        "es": "Consulta por los próximos retiros",
    },
    "RYS TTC200": {
        "zh": "RYS TTC200",
        "ja": "RYS TTC200",
        "es": "RYS TTC200",
    },
    "Hatha & Ashtanga - Foundation · Discipline · Transformation": {
        "zh": "哈他与阿斯汤加 - 基础 · 自律 · 蜕变",
        "ja": "ハタとアシュタンガ - 基礎 · 鍛錬 · 変容",
        "es": "Hatha y Ashtanga - Base · Disciplina · Transformación",
    },
    "10 Day Retreat": {
        "zh": "10 天静修营",
        "ja": "10日間リトリート",
        "es": "Retiro de 10 días",
    },
    "Yoga · Healing · Transformation - Immerse · Rebalance · Renew": {
        "zh": "瑜伽 · 疗愈 · 蜕变 - 沉浸 · 平衡 · 焕新",
        "ja": "ヨガ · 癒やし · 変容 - 没入 · 調和 · 再生",
        "es": "Yoga · Sanación · Transformación - Sumérgete · Reequilibra · Renueva",
    },
    "RYS TTC300": {
        "zh": "RYS TTC300",
        "ja": "RYS TTC300",
        "es": "RYS TTC300",
    },
    "Advanced Yoga Teacher Training - Deepen · Integrate · Teach": {
        "zh": "高级瑜伽教师培训 - 深化 · 融合 · 教学",
        "ja": "上級ヨガ指導者養成 - 深める · 統合する · 教える",
        "es": "Formación avanzada de profesores de yoga - Profundiza · Integra · Enseña",
    },
    "RYS TTC500": {
        "zh": "RYS TTC500",
        "ja": "RYS TTC500",
        "es": "RYS TTC500",
    },
    "Advanced Yoga Teacher Training - Refine · Express · Lead": {
        "zh": "高级瑜伽教师培训 - 精进 · 表达 · 引领",
        "ja": "上級ヨガ指導者養成 - 磨く · 表現する · 導く",
        "es": "Formación avanzada de profesores de yoga - Perfecciona · Expresa · Lidera",
    },
    "Tantra": {
        "zh": "坦特罗",
        "ja": "タントラ",
        "es": "Tantra",
    },
    "Yoga · Healing · Higher Union - Awaken · Unite · Transcend": {
        "zh": "瑜伽 · 疗愈 · 更高的合一 - 觉醒 · 合一 · 超越",
        "ja": "ヨガ · 癒やし · 高次の結合 - 目覚め · 結合 · 超越",
        "es": "Yoga · Sanación · Unión superior - Despierta · Une · Trasciende",
    },
    "Tarot Learning Package": {
        "zh": "塔罗学习套装",
        "ja": "タロット学習パッケージ",
        "es": "Paquete de aprendizaje de tarot",
    },
    "Vedic Tarot with NumberSaySo - Syllabus, Workbook and a free Question Techniques booklet": {
        "zh": "吠陀塔罗与 NumberSaySo - 课程大纲、练习册，附提问技巧手册",
        "ja": "ヴェーダのタロットと NumberSaySo - シラバス、ワークブック、質問テクニック集付き",
        "es": "Tarot védico con NumberSaySo - temario, cuaderno y cuadernillo de técnicas de preguntas incluido",
    },
}
