import type { Metadata } from 'next';
import { Geist, Geist_Mono } from 'next/font/google';
import './globals.css';
import './classic-buttons.css';
import './ui-polish.css';

const geistSans = Geist({
  variable: '--font-geist-sans',
  subsets: ['latin'],
});

const geistMono = Geist_Mono({
  variable: '--font-geist-mono',
  subsets: ['latin'],
});

export const metadata: Metadata = {
  metadataBase: new URL('http://127.0.0.1:3002'),
  alternates: { canonical: '/' },
  title: 'MP4toMTV — AI Lyric Video Workshop',
  description: 'Create a song brief, add music and art, then render a synchronized 1080p lyric video.',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <head>
        <script dangerouslySetInnerHTML={{ __html: `if(location.hostname==='localhost'||(/^127\\.0\\.0\\.\\d+$/.test(location.hostname)&&location.hostname!=='127.0.0.1')){location.replace('http://127.0.0.1:3002'+location.pathname+location.search+location.hash)}` }} />
      </head>
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased`}
      >
        {children}
      </body>
    </html>
  );
}
