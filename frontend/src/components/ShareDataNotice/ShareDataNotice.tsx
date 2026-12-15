import React, { useEffect, useRef } from 'react';
import { App, Button, Space } from 'antd';
import { useDismissShareNoticeMutation, useSetShareCourseDataMutation } from 'utils/apiHooks/user';
import useSettings from 'hooks/useSettings';

const NOTICE_KEY = 'share-course-data-notice';

// One-time popup for accounts made before the setup step explained popularity
// stats. New users already saw this in the degree wizard (shareNoticeSeen = true).
const ShareDataNotice = () => {
  const { notification, message } = App.useApp();
  const { shareNoticeSeen } = useSettings();
  // mutate functions are stable, so the effect below does not re-run on every render
  const { mutate: dismissNotice } = useDismissShareNoticeMutation();
  const { mutate: setShareCourseData } = useSetShareCourseDataMutation();
  const shown = useRef(false);

  // If the user changes the setting somewhere else (Settings menu, another
  // tab), the notice is no longer needed, so close it.
  useEffect(() => {
    if (shareNoticeSeen && shown.current) notification.destroy(NOTICE_KEY);
  }, [shareNoticeSeen, notification]);

  useEffect(() => {
    if (shareNoticeSeen || shown.current) return;
    shown.current = true;

    // Only close once the server has saved the choice. If saving fails, say so
    // and keep the notice open so the user can try again.
    let saving = false;
    const close = (share: boolean) => {
      if (saving) return;
      saving = true;
      const options = {
        onSuccess: () => {
          notification.destroy(NOTICE_KEY);
          if (!share) message.success('Sharing has been turned off');
        },
        onError: () => {
          saving = false;
          message.error("Couldn't save your choice. Please try again.");
        }
      };
      // Setting the value also marks the notice as seen on the server
      if (share) dismissNotice(undefined, options);
      else setShareCourseData(false, options);
    };

    notification.info({
      key: NOTICE_KEY,
      placement: 'bottomRight',
      duration: false,
      title: 'Your plan is counted in popular electives',
      description: (
        <>
          <p>
            Circles already counts the electives in your plan, together with other students in your
            degree, to show which electives are popular. It&apos;s anonymous: no names or marks are
            shared.
          </p>
          <p>You can change this at any time:</p>
          <ol style={{ paddingLeft: 20, margin: 0 }}>
            <li>Open the Term Planner.</li>
            <li>Click the gear (Settings) icon.</li>
            <li>Turn off &quot;Share Course Data&quot;.</li>
          </ol>
        </>
      ),
      // Equal weight: neither choice is pushed over the other
      actions: (
        <Space>
          <Button onClick={() => close(false)}>Turn off sharing</Button>
          <Button onClick={() => close(true)}>Keep sharing</Button>
        </Space>
      ),
      onClose: () => close(true)
    });
  }, [shareNoticeSeen, notification, message, dismissNotice, setShareCourseData]);

  return null;
};

export default ShareDataNotice;
